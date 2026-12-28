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
Sends one test email, to yourself, the way feedback is sent:

    uv run python -m lata.email_check --to you@university.edu

With SMTP it asks for your password (not shown, not stored), so run it in your own terminal.
"""

import argparse
import sys
from pathlib import Path

import yaml


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Send yourself a test email with LaTA's email settings")
    ap.add_argument("--to", required=True)
    ap.add_argument("--config", type=Path, default=Path("config.yaml"))
    a = ap.parse_args(argv)
    if not a.config.exists():
        print(f"❌ {a.config} does not exist")
        return 1
    from lata.emailer import FeedbackEmailer
    mailer = FeedbackEmailer(config_path=str(a.config))
    try:
        if mailer.email_backend == "applescript":
            mailer.authenticate_applescript()
        else:
            mailer.authenticate()
    except Exception as e:
        print(f"❌ {e}")
        return 1
    ok = mailer.send_plain_email(a.to, "LaTA test email", "This is a test. LaTA can send email with these settings.\n")
    if ok:
        print(f"✅ Sent to {a.to}. Check that it arrived, and not as spam.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
