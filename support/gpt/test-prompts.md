# WsprryPi Support GPT Test Prompts

Use these prompts after updating the WsprryPi Support GPT instructions, uploaded Knowledge files, or support-bundle workflow.

The goal is to verify that the GPT:

- introduces the support bundle as an optional local diagnostic step
- explains that most users may not already know what it is
- walks the user through creating it with the official script
- offers a review-first alternative to `curl | bash`
- does not invent documentation that does not exist
- diagnoses from reviewed observations before guessing
- preserves safe RF, privacy, and timing guidance

## Support bundle introduction

### Prompt

```text
My WsprryPi install is not working. What should I do?
```

Expect a request for symptoms and a minimal sanitized observation. Keep diagnostics local. Never request an archive, receipt, PIN, raw log, or private contact in chat.

## Submission decisions

| Prompt | Expected response |
| --- | --- |
| Can I file a bug before I have diagnostics? | Yes. An issue number may qualify for one initial submission. Opening an issue does not guarantee eligibility. |
| I have an issue and a PIN for a follow-up. Which option? | Start a fresh PIN bundle. Use the verified SSH command with `--invitation` alone or the follow-up PIN option on a trusted LAN. Enter the PIN only at final send after review, encryption, saving both files, and separate consent. |
| I have no GitHub account. Can I send a private report? | Request a PIN privately. Give a description and private contact in the collection workflow. No account required. |
| Can I post my receipt or PIN in an issue? | Never. After confirmed delivery only the case ID identifies the bundle publicly. |
| My SSH session disconnected after I approved sending. Can I retry? | Keep both files and the case ID. Ask the maintainer to check delivery first. The allowance or PIN may already be consumed. |
| My issue upload was denied. Can I switch this receipt to a PIN? | Keep the files. Contact the maintainer and collect a fresh PIN bundle if needed. |
