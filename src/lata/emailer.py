#!/usr/bin/env python3
# LaTA Grading System - Automated grading workflow using open-source LLMs.
# Copyright (C) 2026 Jesse A. Rodriguez
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""
Email notification module for LaTA grading system.

This module handles sending feedback PDFs to students via SMTP with:
- Secure credential prompting (no storage)
- Retry logic with exponential backoff
- Delivery tracking and error reporting
- Dry-run and test-recipient modes
"""

import smtplib
import ssl
import time
import getpass
import re
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional
from email.message import EmailMessage

import yaml
from lata.ingest import StudentSubmission

# Import AppleScript mailer for macOS
try:
    from lata.applescript_mailer import (
        send_email_via_applescript,
        test_mail_configuration,
        get_mail_accounts
    )
    APPLESCRIPT_AVAILABLE = True
except ImportError:
    APPLESCRIPT_AVAILABLE = False


# Notices to students whose submission is incomplete, so there is nothing to grade yet.
# Each kind can be overridden with email.<kind>_subject_template / <kind>_body_template in
# config.yaml, using {student_name} and {assignment_name}.
NOTICE_TEMPLATES = {
    # Submitted a PDF but no .tex file (send-feedback, and the watcher)
    'missing_tex': (
        "{assignment_name}: your .tex file is missing",
        """Hello {student_name},

We received your PDF submission for {assignment_name}, but no matching .tex file was submitted to the LaTeX assignment on Gradescope, so your work could not be graded.

Please submit your .tex file as soon as possible. Without it you will receive a zero on this assignment, and late penalties will continue to accrue until it is submitted.

If you believe you already submitted it, please contact your instructor or TA.

Best regards,
LaTA Grading System"""),
    # Submitted a .tex file but no PDF (the watcher)
    'missing_pdf': (
        "ACTION REQUIRED: {assignment_name} PDF missing - late penalty accruing",
        """Hello {student_name},

We received your .tex file for {assignment_name}, but no matching PDF was submitted to the PDF assignment on Gradescope.

YOUR SUBMISSION IS INCOMPLETE AND A LATE PENALTY IS ACCRUING RIGHT NOW. Lateness is determined by the later of your two submissions, so the penalty keeps growing until your PDF is submitted. Your feedback will not be released until then.

Please submit your PDF as soon as possible.

If you believe you already submitted it, please contact your instructor or TA.

Best regards,
LaTA Grading System"""),
    # Corrections: a new PDF but no corrections .tex file
    'missing_tex_corrections': (
        "{assignment_name}: your corrections .tex file is missing",
        """Hello {student_name},

We received a new PDF for {assignment_name}, but no matching .tex file was submitted to the corrections assignment on Gradescope, so your corrections cannot be graded.

Please submit your corrections .tex file as soon as possible.

If you believe you already submitted it, please contact your instructor or TA.

Best regards,
LaTA Grading System"""),
}

# Corrections feedback for a student who did not resubmit their compiled PDF: the
# corrections submission is incomplete, so the corrections grade is not applied.
# Override with email.corrections_no_pdf_subject_template / corrections_no_pdf_body_template.
CORRECTIONS_NO_PDF_SUBJECT = "{assignment_name} corrections graded - PDF not resubmitted, corrections not applied"
CORRECTIONS_NO_PDF_BODY = """Hello {student_name},

Your corrected submission for {assignment_name} has been graded. Please see the attached PDF for detailed feedback from the LaTA evaluation system.

IMPORTANT: You did not resubmit your compiled PDF to the linked Canvas assignment, so your corrections submission is incomplete and your corrections grade will NOT be applied to the assignment.

If you have questions about your grade, please contact your instructor or TA.

Best regards,
LaTA Grading System"""

# Kept for anything importing the old names
DEFAULT_MISSING_TEX_SUBJECT, DEFAULT_MISSING_TEX_BODY = NOTICE_TEMPLATES['missing_tex']


class FeedbackEmailer:
    """
    Handles sending feedback PDFs to students via SMTP.

    Features:
    - Secure credential prompting (getpass)
    - Retry logic with exponential backoff (2s, 4s, 8s)
    - Delivery tracking to YAML metadata
    - Dry-run mode for testing
    - Support for test recipient filtering
    """

    def __init__(self, config_path: str = "config.yaml", output_dir: str = None, is_corrections_mode: bool = False,
                 config: dict = None):
        """
        Initialize emailer with configuration.

        Args:
            config_path: Path to config.yaml
            output_dir: Output directory for feedback PDFs and delivery tracking
            is_corrections_mode: If True, use corrections email template
            config: Already-loaded configuration; used instead of reading config_path
        """
        # Load configuration
        if config is None:
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)

        self.config = config
        self.email_config = config.get('email', {})
        self.grading_config = config.get('grading', {})
        self.is_corrections_mode = is_corrections_mode

        # Email backend selection ('smtp' or 'applescript')
        self.email_backend = self.email_config.get('backend', 'smtp').lower()

        # Validate backend
        if self.email_backend not in ['smtp', 'applescript']:
            print(f"⚠️  Warning: Unknown email backend '{self.email_backend}', falling back to SMTP")
            self.email_backend = 'smtp'

        if self.email_backend == 'applescript' and not APPLESCRIPT_AVAILABLE:
            print("⚠️  Warning: AppleScript backend requested but not available, falling back to SMTP")
            self.email_backend = 'smtp'

        # SMTP settings
        self.smtp_server = self.email_config.get('smtp_server')
        self.smtp_port = self.email_config.get('smtp_port', 25)
        self.use_ssl = self.email_config.get('use_ssl', False)
        self.use_tls = self.email_config.get('use_tls', True)
        self.timeout = self.email_config.get('timeout', 30)

        # Email content templates
        self.subject_template = self.email_config.get(
            'subject_template',
            '{assignment_name} has been graded, your feedback is ready'
        )
        self.from_name = self.email_config.get('from_name', 'LaTA Grading System')
        self.body_template = self.email_config.get('body_template', '')
        self.corrections_no_pdf_subject_template = self.email_config.get(
            'corrections_no_pdf_subject_template', CORRECTIONS_NO_PDF_SUBJECT)
        self.corrections_no_pdf_body_template = self.email_config.get(
            'corrections_no_pdf_body_template', CORRECTIONS_NO_PDF_BODY)
        # Corrections mode: (name, sid, email) -> True if a PDF newer than the student's
        # original submission exists, False if not, None if it cannot be told. Set by the
        # caller (post_grading.py send-feedback, the watcher); see
        # lata.ledger.corrections_pdf_check. None means no check.
        self.corrections_pdf_check = None
        self.notice_templates = {
            kind: (self.email_config.get(f'{kind}_subject_template', subject),
                   self.email_config.get(f'{kind}_body_template', body))
            for kind, (subject, body) in NOTICE_TEMPLATES.items()
        }

        # Error handling settings
        self.max_retries = self.email_config.get('max_retries', 3)
        self.retry_delay = self.email_config.get('retry_delay', 2)
        self.batch_delay = self.email_config.get('batch_delay', 0.5)

        # Output directory and delivery tracking
        if output_dir is None:
            assignment_name = self.grading_config.get('assignment_name', 'Assignment')
            output_dir = f"data/output/{assignment_name}_Feedback"

        self.output_dir = Path(output_dir)
        self.delivery_file = self.output_dir / "email_delivery.yaml"

        # Initialize delivery tracking
        self.delivery_data = self._load_delivery_tracking()

        # AppleScript settings
        applescript_config = self.email_config.get('applescript', {})
        self.applescript_from_account = applescript_config.get('from_account', None)

        # SMTP connection (initialized during authenticate())
        self.smtp_connection = None
        self.from_email = None
        self.username = None
        self.password = None

    def _load_delivery_tracking(self) -> Dict:
        """Load existing delivery tracking data or create new"""
        if self.delivery_file.exists():
            with open(self.delivery_file, 'r') as f:
                return yaml.safe_load(f) or {}

        return {
            'metadata': {
                'last_run': None,
                'total_sent': 0,
                'total_failed': 0
            },
            'delivered': {},
            'failed': {}
        }

    def _save_delivery_tracking(self):
        """Save delivery tracking data to YAML file"""
        self.delivery_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.delivery_file, 'w') as f:
            yaml.dump(self.delivery_data, f, default_flow_style=False, sort_keys=False)

    def _validate_email(self, email: str) -> bool:
        """
        Validate email address format.

        Args:
            email: Email address to validate

        Returns:
            True if valid, False otherwise
        """
        # Basic email regex
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

        if not re.match(pattern, email):
            return False

        # Safety check: an address outside the university's domain (email.student_domain)
        domain = str(self.email_config.get('student_domain') or '').lstrip('@').lower()
        if domain and not re.search(rf'[@.]{re.escape(domain)}$', email.lower()):
            print(f"⚠️  Warning: not a {domain} address: {email}")

        return True

    def authenticate(self, username: str = None, password: str = None):
        """
        Authenticate with SMTP server and test connection.

        Args:
            username: SMTP username (prompts if None)
            password: SMTP password (prompts if None)
        """
        print("=" * 80)
        print("SMTP AUTHENTICATION")
        print("=" * 80)
        print()

        if not self.smtp_server:
            raise RuntimeError("email.smtp_server is not set in the config (your university's outgoing mail server)")

        # Prompt for credentials if not provided
        if username is None:
            username = input(f"SMTP Username (your institutional email): ")

        if password is None:
            password = getpass.getpass(f"SMTP Password for {username}: ")

        self.username = username
        self.password = password
        self.from_email = username  # Use username as from_email

        print(f"📧 Connecting to {self.smtp_server}:{self.smtp_port}...")

        try:
            # Test SMTP connection
            if self.use_ssl:
                # Direct SSL connection (port 465)
                context = ssl.create_default_context()
                self.smtp_connection = smtplib.SMTP_SSL(
                    self.smtp_server,
                    self.smtp_port,
                    timeout=self.timeout,
                    context=context
                )
            else:
                # Standard connection with STARTTLS (port 25)
                self.smtp_connection = smtplib.SMTP(
                    self.smtp_server,
                    self.smtp_port,
                    timeout=self.timeout
                )

                if self.use_tls:
                    context = ssl.create_default_context()
                    self.smtp_connection.starttls(context=context)

            # Authenticate
            print(f"🔐 Authenticating as {username}...")
            self.smtp_connection.login(self.username, self.password)

            print("✅ Authentication successful!")
            print()

        except smtplib.SMTPAuthenticationError as e:
            print(f"❌ Authentication failed: {e}")
            print()
            print("Troubleshooting tips:")
            print("  - Verify your username and password are correct")
            print("  - OSU uses SSO with Duo 2FA - you may need an app-specific password")
            print("  - Contact IT support if authentication continues to fail")
            raise
        except Exception as e:
            print(f"❌ SMTP connection failed: {e}")
            print()
            print("Troubleshooting tips:")
            print(f"  - Verify SMTP server: {self.smtp_server}")
            print(f"  - Verify SMTP port: {self.smtp_port}")
            print("  - Check network connectivity")
            print("  - Try fallback port 465 with SSL if using port 25")
            raise

    def authenticate_applescript(self, from_account: str = None):
        """
        Set up AppleScript email sending (verify Mail.app is configured).

        Args:
            from_account: Email account to send from (prompts if None)
        """
        print("=" * 80)
        print("APPLESCRIPT EMAIL SETUP")
        print("=" * 80)
        print()

        # Test Mail.app configuration
        ready, message = test_mail_configuration()
        print(message)
        print()

        if not ready:
            raise RuntimeError("Mail.app is not properly configured. Please add an email account in Mail.app.")

        # Determine from account
        if from_account is None:
            from_account = self.applescript_from_account

        if from_account is None:
            # Prompt user to select account
            accounts = get_mail_accounts()
            if len(accounts) == 1:
                from_account = accounts[0]
                print(f"📧 Using account: {from_account}")
            else:
                print("Available accounts:")
                for i, account in enumerate(accounts):
                    print(f"  {i + 1}. {account}")
                print()
                choice = input(f"Select account to send from (1-{len(accounts)}): ")
                try:
                    idx = int(choice) - 1
                    if 0 <= idx < len(accounts):
                        from_account = accounts[idx]
                    else:
                        raise ValueError("Invalid choice")
                except ValueError:
                    raise RuntimeError("Invalid account selection")

        # Store the from account
        self.from_email = from_account
        print(f"✅ AppleScript email ready to send from: {from_account}")
        print()

    def missing_corrections_pdf(self, student) -> bool:
        """Corrections mode: did this student fail to resubmit their compiled PDF?"""
        if not self.is_corrections_mode or self.corrections_pdf_check is None:
            return False
        return self.corrections_pdf_check(student.student_name, getattr(student, 'student_sid', ''),
                                          student.student_email) is False

    def _compose_feedback(self, student) -> tuple:
        """Subject and body of a feedback email."""
        assignment_name = self.grading_config.get('assignment_name', 'Assignment')

        # Use different subject and body for corrections mode
        if self.is_corrections_mode:
            base_name = assignment_name.replace('_CORRECTIONS', '')
            if self.missing_corrections_pdf(student):
                # Incomplete: no new PDF, so the corrections grade is not applied
                return (self.corrections_no_pdf_subject_template.format(assignment_name=base_name),
                        self.corrections_no_pdf_body_template.format(
                            student_name=student.student_name, assignment_name=base_name))

            # Corrections mode: indicate final grade
            subject = f"{base_name} corrections have been graded - final grade"

            # Corrections email body
            body = f"""Hello {student.student_name},

Your corrected submission for {base_name} has been graded. Please see the attached PDF for detailed feedback from the LaTA evaluation system.

This feedback represents your final grade on this assignment, including any points recovered through corrections and your original late penalty (if applicable).

If you have questions about your grade, please contact your instructor or TA.

Best regards,
LaTA Grading System"""
            return subject, body

        # Normal mode: use configured templates
        subject = self.subject_template.format(assignment_name=assignment_name)
        body = self.body_template.format(
            student_name=student.student_name,
            assignment_name=assignment_name
        )
        return subject, body

    def _create_email_message(self, student: StudentSubmission, pdf_path: Path) -> EmailMessage:
        """
        Construct MIME email message with PDF attachment.

        Args:
            student: StudentSubmission object
            pdf_path: Path to feedback PDF

        Returns:
            EmailMessage ready to send
        """
        msg = EmailMessage()

        subject, body = self._compose_feedback(student)

        msg['Subject'] = subject
        msg['From'] = f"{self.from_name} <{self.from_email}>"
        msg['To'] = student.student_email

        # Set email body
        msg.set_content(body)

        # Attach PDF
        with open(pdf_path, 'rb') as f:
            pdf_data = f.read()

        msg.add_attachment(
            pdf_data,
            maintype='application',
            subtype='pdf',
            filename=pdf_path.name
        )

        return msg

    def _track_delivery(self, student_name: str, status: str, error_msg: str = None,
                       email: str = None, pdf_file: str = None, attempts: int = 1):
        """
        Record delivery status to metadata file.

        Args:
            student_name: Student name (safe filename format)
            status: 'delivered' or 'failed'
            error_msg: Error message if failed
            email: Student email address
            pdf_file: PDF filename
            attempts: Number of attempts made
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if status == 'delivered':
            self.delivery_data['delivered'][student_name] = {
                'email': email,
                'sent_at': timestamp,
                'pdf_file': pdf_file
            }
            self.delivery_data['metadata']['total_sent'] += 1

            # Remove from failed if previously there
            if student_name in self.delivery_data['failed']:
                del self.delivery_data['failed'][student_name]

        elif status == 'failed':
            self.delivery_data['failed'][student_name] = {
                'email': email,
                'attempts': attempts,
                'last_error': error_msg,
                'pdf_file': pdf_file
            }
            self.delivery_data['metadata']['total_failed'] += 1

        self.delivery_data['metadata']['last_run'] = timestamp
        self._save_delivery_tracking()

    def send_single_feedback(self, student: StudentSubmission, pdf_path: Path,
                            retry_count: int = 0, dry_run: bool = False) -> bool:
        """
        Send individual feedback email with retry logic.

        Args:
            student: StudentSubmission object
            pdf_path: Path to feedback PDF
            retry_count: Current retry attempt (0-indexed)
            dry_run: If True, simulate without sending

        Returns:
            True if successful, False if failed
        """
        # Validate email
        if not self._validate_email(student.student_email):
            print(f"❌ {student.student_name}: Invalid email address '{student.student_email}'")
            self._track_delivery(
                student_name=student.student_name.replace(" ", "_").replace("(", "").replace(")", ""),
                status='failed',
                error_msg="Invalid email address format",
                email=student.student_email,
                pdf_file=pdf_path.name,
                attempts=1
            )
            return False

        # Check PDF exists
        if not pdf_path.exists():
            print(f"❌ {student.student_name}: PDF not found at {pdf_path}")
            self._track_delivery(
                student_name=student.student_name.replace(" ", "_").replace("(", "").replace(")", ""),
                status='failed',
                error_msg="PDF file not found",
                email=student.student_email,
                pdf_file=pdf_path.name,
                attempts=1
            )
            return False

        # Check PDF size (warn if >5MB, reject if >25MB)
        pdf_size_mb = pdf_path.stat().st_size / (1024 * 1024)
        if pdf_size_mb > 25:
            print(f"❌ {student.student_name}: PDF too large ({pdf_size_mb:.1f}MB > 25MB limit)")
            self._track_delivery(
                student_name=student.student_name.replace(" ", "_").replace("(", "").replace(")", ""),
                status='failed',
                error_msg=f"PDF exceeds size limit ({pdf_size_mb:.1f}MB)",
                email=student.student_email,
                pdf_file=pdf_path.name,
                attempts=1
            )
            return False
        elif pdf_size_mb > 5:
            print(f"⚠️  {student.student_name}: Large PDF ({pdf_size_mb:.1f}MB)")

        # Dry-run mode
        if dry_run:
            print(f"[DRY-RUN] Would send to {student.student_name} ({student.student_email}): {pdf_path.name}")
            return True

        # Route to appropriate backend
        if self.email_backend == 'applescript':
            return self._send_via_applescript(student, pdf_path, retry_count)
        else:
            return self._send_via_smtp(student, pdf_path, retry_count)

    def _send_via_smtp(self, student: StudentSubmission, pdf_path: Path, retry_count: int) -> bool:
        """Send email via SMTP (original implementation)"""
        try:
            # Create email message
            msg = self._create_email_message(student, pdf_path)

            # Send email
            self.smtp_connection.send_message(msg)

            print(f"✅ {student.student_name} ({student.student_email})")

            # Track successful delivery
            self._track_delivery(
                student_name=student.student_name.replace(" ", "_").replace("(", "").replace(")", ""),
                status='delivered',
                email=student.student_email,
                pdf_file=pdf_path.name
            )

            return True

        except (smtplib.SMTPException, OSError) as e:
            # Network or server error - retry with exponential backoff
            if retry_count < self.max_retries:
                delay = self.retry_delay * (2 ** retry_count)
                print(f"⚠️  {student.student_name}: Send failed ({e}), retrying in {delay}s...")
                time.sleep(delay)
                return self._send_via_smtp(student, pdf_path, retry_count + 1)
            else:
                # Max retries exceeded
                print(f"❌ {student.student_name}: Failed after {self.max_retries + 1} attempts - {e}")
                self._track_delivery(
                    student_name=student.student_name.replace(" ", "_").replace("(", "").replace(")", ""),
                    status='failed',
                    error_msg=str(e),
                    email=student.student_email,
                    pdf_file=pdf_path.name,
                    attempts=self.max_retries + 1
                )
                return False

        except Exception as e:
            # Unexpected error
            print(f"❌ {student.student_name}: Unexpected error - {e}")
            self._track_delivery(
                student_name=student.student_name.replace(" ", "_").replace("(", "").replace(")", ""),
                status='failed',
                error_msg=f"Unexpected error: {str(e)}",
                email=student.student_email,
                pdf_file=pdf_path.name,
                attempts=retry_count + 1
            )
            return False

    def _send_via_applescript(self, student: StudentSubmission, pdf_path: Path, retry_count: int) -> bool:
        """Send email via AppleScript (Mac Mail.app)"""

        subject, body = self._compose_feedback(student)

        # Send via AppleScript
        success, error = send_email_via_applescript(
            to=student.student_email,
            subject=subject,
            body=body,
            attachment_path=str(pdf_path),
            from_account=self.from_email
        )

        if success:
            print(f"✅ {student.student_name} ({student.student_email})")

            # Track successful delivery
            self._track_delivery(
                student_name=student.student_name.replace(" ", "_").replace("(", "").replace(")", ""),
                status='delivered',
                email=student.student_email,
                pdf_file=pdf_path.name
            )
            return True
        else:
            # Failed - retry with exponential backoff
            if retry_count < self.max_retries:
                delay = self.retry_delay * (2 ** retry_count)
                print(f"⚠️  {student.student_name}: Send failed ({error}), retrying in {delay}s...")
                time.sleep(delay)
                return self._send_via_applescript(student, pdf_path, retry_count + 1)
            else:
                # Max retries exceeded
                print(f"❌ {student.student_name}: Failed after {self.max_retries + 1} attempts - {error}")
                self._track_delivery(
                    student_name=student.student_name.replace(" ", "_").replace("(", "").replace(")", ""),
                    status='failed',
                    error_msg=error,
                    email=student.student_email,
                    pdf_file=pdf_path.name,
                    attempts=self.max_retries + 1
                )
                return False

    def _display_assignment_name(self) -> str:
        name = self.grading_config.get('assignment_name', 'Assignment')
        if name.endswith('_CORRECTIONS'):
            return name[:-len('_CORRECTIONS')] + " corrections"
        return name

    def _send_plain(self, to: str, subject: str, body: str) -> tuple:
        """Send one email without an attachment. Returns (ok, error)."""
        if self.email_backend == 'applescript':
            return send_email_via_applescript(
                to=to, subject=subject, body=body,
                attachment_path=None, from_account=self.from_email)
        msg = EmailMessage()
        msg['Subject'] = subject
        msg['From'] = f"{self.from_name} <{self.from_email}>"
        msg['To'] = to
        msg.set_content(body)
        try:
            self.smtp_connection.send_message(msg)
            return True, None
        except Exception as e:
            return False, str(e)

    def send_plain_email(self, to: str, subject: str, body: str) -> bool:
        """Send a plain email (e.g. a status message to the instructor), with retries."""
        error = None
        for attempt in range(self.max_retries + 1):
            ok, error = self._send_plain(to, subject, body)
            if ok:
                return True
            if attempt < self.max_retries:
                time.sleep(self.retry_delay * (2 ** attempt))
        print(f"❌ Could not email {to}: {error}")
        return False

    def ensure_connection(self) -> bool:
        """Reconnect to the SMTP server if the session has dropped, using the credentials
        given at startup (kept in memory only). A long-running watcher needs this: servers
        close idle connections. Always True for AppleScript, which has no session."""
        if self.email_backend != 'smtp' or self.smtp_connection is None:
            return True
        try:
            if self.smtp_connection.noop()[0] == 250:
                return True
        except Exception:
            pass
        if not (self.username and self.password):
            return False
        try:
            self.authenticate(username=self.username, password=self.password)
            return True
        except Exception:
            return False

    def send_missing_tex_notice(self, student: Dict, dry_run: bool = False) -> bool:
        """Tell a student who submitted a PDF but no .tex file that nothing could be graded."""
        return self.send_notice(student, 'missing_tex', dry_run=dry_run)

    def notice_sent(self, student_name: str, kind: str) -> bool:
        key = student_name.replace(" ", "_").replace("(", "").replace(")", "")
        return key in self.delivery_data.get(f'{kind}_notified', {})

    def send_notice(self, student: Dict, kind: str, dry_run: bool = False) -> bool:
        """Email a student that their submission is incomplete (see NOTICE_TEMPLATES).

        `student` needs 'name' and 'email' (an entry from
        GradescopeIngestor.find_pdf_only_submitters() works). No attachment. Tracked under
        <kind>_notified in email_delivery.yaml, apart from feedback deliveries, so a later
        run neither resends it nor counts it as feedback.
        """
        name, email = student['name'], student['email']
        key = name.replace(" ", "_").replace("(", "").replace(")", "")
        notified = self.delivery_data.setdefault(f'{kind}_notified', {})
        failed = self.delivery_data.setdefault(f'{kind}_failed', {})
        label = kind.replace('_', ' ').replace('missing tex', 'missing .tex').replace('missing pdf', 'missing PDF')

        if not self._validate_email(email):
            print(f"❌ {name}: Invalid email address '{email}' ({label} notice)")
            failed[key] = {'email': email, 'attempts': 1, 'last_error': "Invalid email address format"}
            self._save_delivery_tracking()
            return False

        if dry_run:
            print(f"[DRY-RUN] Would send {label} notice to {name} ({email})")
            return True

        subject_template, body_template = self.notice_templates[kind]
        assignment_name = self._display_assignment_name()
        subject = subject_template.format(assignment_name=assignment_name)
        body = body_template.format(student_name=name, assignment_name=assignment_name)

        error = None
        for attempt in range(self.max_retries + 1):
            ok, error = self._send_plain(email, subject, body)
            if ok:
                print(f"📨 {name} ({email}): {label} notice sent")
                notified[key] = {'email': email,
                                 'sent_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                 'reason': student.get('reason', '')}
                failed.pop(key, None)
                self._save_delivery_tracking()
                return True
            if attempt < self.max_retries:
                delay = self.retry_delay * (2 ** attempt)
                print(f"⚠️  {name}: Send failed ({error}), retrying in {delay}s...")
                time.sleep(delay)

        print(f"❌ {name}: {label} notice failed after {self.max_retries + 1} attempts - {error}")
        failed[key] = {'email': email, 'attempts': self.max_retries + 1, 'last_error': error}
        self._save_delivery_tracking()
        return False

    def _show_email_preview_and_confirm(self, pdf_matches: List[Tuple],
                                        notices: List[Dict] = None) -> None:
        """
        Display a preview of all emails that will be sent and require user confirmation.
        This is a safety check to prevent sending emails to wrong students.

        Args:
            pdf_matches: List of (student, pdf_path) tuples
        """
        print()
        print("=" * 80)
        print("📋 EMAIL PREVIEW - PLEASE VERIFY BEFORE SENDING")
        print("=" * 80)
        print()
        print("The following emails will be sent:")
        print()

        # Show first 10 in detail, then summary for rest
        preview_limit = 10

        for i, (student, pdf_path) in enumerate(pdf_matches[:preview_limit]):
            pdf_size = pdf_path.stat().st_size / 1024  # KB
            print(f"{i+1:3d}. {student.student_name:<30} → {student.student_email}")
            print(f"     PDF: {pdf_path.name} ({pdf_size:.1f} KB)")
            if self.missing_corrections_pdf(student):
                print("     ⚠️  No new PDF: email says the corrections grade will NOT be applied")
            print()

        if len(pdf_matches) > preview_limit:
            print(f"... and {len(pdf_matches) - preview_limit} more students")
            print()

        no_pdf = [student for student, _ in pdf_matches if self.missing_corrections_pdf(student)]
        if no_pdf:
            print(f"Corrections without a new PDF -- {len(no_pdf)} student(s) will be told their "
                  f"corrections grade will NOT be applied:")
            print()
            for student in no_pdf:
                print(f"     {student.student_name:<30} → {student.student_email}")
            print()

        if notices:
            print(f"Missing .tex notices (no attachment) -- {len(notices)} student(s) "
                  f"submitted a PDF but no .tex file:")
            print()
            for student in notices:
                print(f"     {student['name']:<30} → {student['email']}  ({student['reason']})")
            print()

        # Summary statistics
        total_size = sum(pdf_path.stat().st_size for _, pdf_path in pdf_matches) / (1024 * 1024)  # MB
        print("=" * 80)
        print(f"Total: {len(pdf_matches)} feedback emails | Total size: {total_size:.1f} MB"
              + (f" | {len(notices)} missing .tex notices" if notices else ""))
        print("=" * 80)
        print()

        # Require explicit confirmation
        print("⚠️  IMPORTANT: Please verify the student names match the email addresses!")
        print()
        confirm = input("Type 'YES' to send these emails (anything else to cancel): ")

        if confirm != 'YES':
            print()
            print("❌ Cancelled by user. No emails were sent.")
            print()
            raise RuntimeError("Email sending cancelled by user")

        print()
        print("✅ Confirmed. Starting to send emails...")
        print()

    def send_feedback_batch(self, submissions: List[StudentSubmission],
                           dry_run: bool = False,
                           test_recipients: List[str] = None,
                           force_resend: bool = False,
                           missing_tex: List[Dict] = None):
        """
        Send feedback PDFs to all students in batch.

        Args:
            submissions: List of StudentSubmission objects
            dry_run: If True, simulate without sending
            test_recipients: List of email addresses to send to (testing mode)
            force_resend: If True, resend even if already delivered
            missing_tex: Students who submitted a PDF but no .tex file
                (GradescopeIngestor.find_pdf_only_submitters); each gets a notice instead
        """
        print("=" * 80)
        print("SENDING FEEDBACK EMAILS")
        print("=" * 80)
        print()

        assignment_name = self.grading_config.get('assignment_name', 'Assignment')

        # Filter test recipients if specified
        if test_recipients:
            print(f"🧪 TEST MODE: Only sending to {len(test_recipients)} recipient(s)")
            submissions = [s for s in submissions if s.student_email in test_recipients]
            print(f"   Filtered to {len(submissions)} student(s)")
            print()

        if dry_run:
            print("🧪 DRY-RUN MODE: No emails will actually be sent")
            print()

        # Match PDFs to students
        pdf_matches = []
        missing_pdfs = []

        for student in submissions:
            # Generate safe filename (same logic as reporter.py)
            safe_name = student.student_name.replace(" ", "_").replace("(", "").replace(")", "")

            # Check for versioned PDFs (_v2, _v3, etc.)
            pdf_path = self.output_dir / f"Feedback_{safe_name}.pdf"

            if not pdf_path.exists():
                # Try to find versioned PDF
                versioned_pdfs = list(self.output_dir.glob(f"Feedback_{safe_name}_v*.pdf"))
                if versioned_pdfs:
                    # Use latest version (highest number)
                    pdf_path = max(versioned_pdfs, key=lambda p: int(p.stem.split('_v')[-1]))
                else:
                    missing_pdfs.append(student.student_name)
                    continue

            # Check if already sent (skip unless force_resend)
            if not force_resend and safe_name in self.delivery_data['delivered']:
                print(f"⏭️  {student.student_name}: Already sent (use --force-resend to override)")
                continue

            pdf_matches.append((student, pdf_path))

        if missing_pdfs:
            print(f"⚠️  Warning: {len(missing_pdfs)} student(s) missing PDFs:")
            for name in missing_pdfs[:5]:  # Show first 5
                print(f"     - {name}")
            if len(missing_pdfs) > 5:
                print(f"     ... and {len(missing_pdfs) - 5} more")
            print()

        # Students with a PDF but no .tex file: a notice instead of feedback
        notices = []
        for student in missing_tex or []:
            if test_recipients and student['email'] not in test_recipients:
                continue
            key = student['name'].replace(" ", "_").replace("(", "").replace(")", "")
            if not force_resend and key in self.delivery_data.get('missing_tex_notified', {}):
                print(f"⏭️  {student['name']}: Missing .tex notice already sent "
                      f"(use --force-resend to override)")
                continue
            notices.append(student)

        if not pdf_matches and not notices:
            print("❌ No emails to send (all already delivered or PDFs missing)")
            return

        # SAFETY CHECK: Show preview and require confirmation (unless dry-run or test mode)
        if not dry_run and not test_recipients:
            self._show_email_preview_and_confirm(pdf_matches, notices)

        if pdf_matches:
            print(f"📊 Sending to {len(pdf_matches)} student(s)...")
            print()

        # Send emails
        sent_count = 0
        failed_count = 0

        for student, pdf_path in pdf_matches:
            success = self.send_single_feedback(student, pdf_path, dry_run=dry_run)

            if success:
                sent_count += 1
            else:
                failed_count += 1

            # Delay between emails to avoid rate limiting
            if not dry_run and success:
                time.sleep(self.batch_delay)

        notice_sent = notice_failed = 0
        if notices:
            print()
            print(f"📨 Sending missing .tex notices to {len(notices)} student(s)...")
            print()
            for student in notices:
                if self.send_missing_tex_notice(student, dry_run=dry_run):
                    notice_sent += 1
                    if not dry_run:
                        time.sleep(self.batch_delay)
                else:
                    notice_failed += 1

        print()
        print("=" * 80)
        print(f"Sent: {sent_count} | Failed: {failed_count}"
              + (f" | Missing .tex notices sent: {notice_sent}, failed: {notice_failed}"
                 if notices else ""))
        print("=" * 80)

    def get_delivery_report(self) -> Dict:
        """
        Generate summary of sent/failed emails.

        Returns:
            Dictionary with delivery statistics
        """
        delivered = self.delivery_data.get('delivered', {})
        failed = self.delivery_data.get('failed', {})

        failures = []
        for student_name, info in failed.items():
            failures.append({
                'student': student_name.replace("_", " "),
                'email': info.get('email', 'Unknown'),
                'error': info.get('last_error', 'Unknown error'),
                'attempts': info.get('attempts', 0)
            })

        notice_failures = [
            {'student': name.replace("_", " "), 'email': info.get('email', 'Unknown'),
             'error': info.get('last_error', 'Unknown error'), 'attempts': info.get('attempts', 0)}
            for name, info in self.delivery_data.get('missing_tex_failed', {}).items()
        ]

        return {
            'total': len(delivered) + len(failed),
            'sent': len(delivered),
            'failed': len(failed),
            'failures': failures,
            'missing_tex_notified': len(self.delivery_data.get('missing_tex_notified', {})),
            'missing_tex_failures': notice_failures,
        }

    def __del__(self):
        """Close SMTP connection on cleanup"""
        if self.smtp_connection:
            try:
                self.smtp_connection.quit()
            except:
                pass
