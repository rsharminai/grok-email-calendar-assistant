# Personal Email & Calendar Assistant

A Python script that connects to your Gmail and Google Calendar to extract event information from emails and create calendar events.

## Features
- Scans recent emails (excludes promotions/social) for potential events (meetings, calls, appointments, deadlines)
- Extracts dates, times, subjects, and descriptions using smart heuristics
- Creates events in your Google Calendar with user confirmation
- Deduplicates similar events
- Handles OAuth authentication securely
- Better nested email body extraction
- Extensible for AI-powered extraction (plug in Grok, OpenAI, etc.)

## Prerequisites
- Python 3.9+
- Google account
- Google Cloud Project with Gmail API and Google Calendar API enabled

## Setup Instructions

### 1. Create Google Cloud Project & Enable APIs
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select existing)
3. Enable **Gmail API** and **Google Calendar API**:
   - APIs & Services → Library → Search and enable both
4. Configure OAuth consent screen:
   - APIs & Services → OAuth consent screen
   - Choose External (or Internal if Workspace)
   - Fill required fields, add your email as test user
5. Create OAuth credentials:
   - APIs & Services → Credentials → Create Credentials → OAuth client ID
   - Application type: **Desktop app**
   - Download the JSON file and rename it to `credentials.json`
   - Place `credentials.json` in the project root

### 2. Install Dependencies
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure Timezone
Edit the `TIMEZONE` variable at the top of `assistant.py` to match your local timezone (e.g., `pytz.timezone("America/Los_Angeles")`).

### 4. Run the Assistant
```bash
python assistant.py
```

On first run, a browser window will open for Google authorization. Grant the requested permissions. A `token.json` will be saved for future runs.

## Usage
The script provides an interactive menu:
1. Scan recent emails for events
2. View upcoming calendar events
3. Exit

When scanning, it shows potential events in a table. You can select which ones to add to your calendar.

## Security Notes
- `credentials.json` and `token.json` contain sensitive data — never commit them to Git (they are in `.gitignore`)
- The app only requests the minimal scopes needed
- You can revoke access anytime in your Google Account settings → Security → Third-party access

## Extending with AI
To improve extraction accuracy, integrate an LLM (e.g., xAI Grok API). Modify the `extract_potential_events` function to send email content to the model and parse structured JSON output for precise date/time/location.

## Troubleshooting
- If authentication fails, delete `token.json` and re-run
- Ensure the OAuth consent screen has your email as a test user
- Check that both APIs are enabled in the Cloud Console
- Adjust the `days` and `max_results` parameters in `fetch_recent_emails` if needed

Built with guidance from Grok. Feel free to customize and automate further (e.g., with cron or GitHub Actions)!
