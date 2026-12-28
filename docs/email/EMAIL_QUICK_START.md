# Email Sending - Quick Start

## TL;DR - Safe Email Sending

```bash
# 1. Verify everything is correct
uv run python verify_email_mappings.py

# 2. Test email system
uv run python -m lata.email_check --to your_email@university.edu

# 3. Test with yourself using real PDFs
uv run python post_grading.py send-feedback --test-recipients your_email@university.edu

# 4. Send to everyone (you'll get a confirmation prompt)
uv run python post_grading.py send-feedback
```

## Built-In Safety Features

✅ **Automatic confirmation prompt** - Must type `YES` to send
✅ **Preview of all emails** - See exactly who gets what
✅ **Test mode** - Send to specific people only
✅ **Dry-run mode** - Simulate without sending
✅ **Already-sent tracking** - Won't spam students

## The Confirmation Prompt

When you run `send-feedback`, you'll see:

```
📋 EMAIL PREVIEW - PLEASE VERIFY BEFORE SENDING

  1. John Smith → jsmith@university.edu
     PDF: Feedback_John_Smith.pdf (245.3 KB)

  2. Jane Doe → jdoe@university.edu
     PDF: Feedback_Jane_Doe.pdf (198.7 KB)

... and 48 more students

Total: 50 students | Total size: 12.3 MB

⚠️  IMPORTANT: Please verify the student names match the email addresses!

Type 'YES' to send these emails (anything else to cancel): _
```

**Only type YES if the mappings look correct!**

## Common Commands

```bash
# Verify mappings (ALWAYS run this first!)
uv run python verify_email_mappings.py

# Export verification to CSV for review
uv run python verify_email_mappings.py --output-csv report.csv

# Test AppleScript email works
uv run python -m lata.email_check --to your_email@university.edu

# Test with specific students
uv run python post_grading.py send-feedback --test-recipients email1 email2 email3

# Dry-run (see what would happen)
uv run python post_grading.py send-feedback --dry-run

# Send to everyone (with confirmation)
uv run python post_grading.py send-feedback

# Resend to everyone (skip already-sent check)
uv run python post_grading.py send-feedback --force-resend
```

## Safety Workflow (30 seconds)

1. `uv run python verify_email_mappings.py` ← Check this passes ✅
2. `uv run python post_grading.py send-feedback --test-recipients you@university.edu` ← Test with yourself
3. Check your email - PDF correct? ✅
4. `uv run python post_grading.py send-feedback` ← Send to everyone
5. Review the preview, type `YES` if correct

That's it! 🎉

## Need More Details?

Read the full guide: `EMAIL_SAFETY_GUIDE.md`
