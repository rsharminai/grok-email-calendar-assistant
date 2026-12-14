#!/usr/bin/env python3
"""
Personal Email & Calendar Assistant
Scans Gmail for potential events and creates them in Google Calendar.
"""

import os
import re
import json
from datetime import datetime, timedelta
from typing import List, Dict, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dateutil import parser as date_parser
import pytz
from rich.console import Console
from rich.table import Table
from rich.prompt import Prompt, Confirm

console = Console()

# Scopes for Gmail (read) and Calendar (read/write)
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.events",
]

# Keywords that suggest an event
EVENT_KEYWORDS = [
    "meeting", "call", "appointment", "interview", "conference",
    "zoom", "teams", "google meet", "schedule", "invite", "event",
    "webinar", "workshop", "lunch", "dinner", "coffee"
]


def authenticate() -> Credentials:
    """Handle OAuth authentication and return credentials."""
    creds = None
    token_path = "token.json"
    creds_path = "credentials.json"

    if not os.path.exists(creds_path):
        console.print("[red]Error: credentials.json not found.[/red]")
        console.print("Please follow the setup instructions in README.md to create it.")
        raise SystemExit(1)

    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as token:
            token.write(creds.to_json())

    return creds


def get_gmail_service(creds: Credentials):
    return build("gmail", "v1", credentials=creds)


def get_calendar_service(creds: Credentials):
    return build("calendar", "v3", credentials=creds)


def fetch_recent_emails(service, max_results: int = 15, days: int = 7) -> List[Dict]:
    """Fetch recent emails from the last N days."""
    try:
        # Query for recent emails
        query = f"newer_than:{days}d"
        results = service.users().messages().list(
            userId="me", q=query, maxResults=max_results
        ).execute()
        messages = results.get("messages", [])

        emails = []
        for msg in messages:
            msg_data = service.users().messages().get(
                userId="me", id=msg["id"], format="full"
            ).execute()

            headers = msg_data.get("payload", {}).get("headers", [])
            subject = next((h["value"] for h in headers if h["name"].lower() == "subject"), "No Subject")
            from_addr = next((h["value"] for h in headers if h["name"].lower() == "from"), "Unknown")
            date_header = next((h["value"] for h in headers if h["name"].lower() == "date"), "")

            # Extract body (simple version - prefer plain text)
            body = ""
            payload = msg_data.get("payload", {})
            if "parts" in payload:
                for part in payload["parts"]:
                    if part.get("mimeType") == "text/plain" and "data" in part.get("body", {}):
                        import base64
                        body = base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="ignore")
                        break
            elif "body" in payload and "data" in payload["body"]:
                import base64
                body = base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="ignore")

            emails.append({
                "id": msg["id"],
                "subject": subject,
                "from": from_addr,
                "date": date_header,
                "body": body[:2000],  # Limit body length
                "snippet": msg_data.get("snippet", "")
            })

        return emails
    except HttpError as error:
        console.print(f"[red]Gmail API error: {error}[/red]")
        return []


def extract_potential_events(emails: List[Dict]) -> List[Dict]:
    """Extract potential calendar events from emails using heuristics."""
    events = []
    now = datetime.now(pytz.UTC)

    for email in emails:
        text = f"{email['subject']} {email['snippet']} {email['body']}".lower()

        # Check if email contains event keywords
        if not any(keyword in text for keyword in EVENT_KEYWORDS):
            continue

        # Try to find dates in the text
        date_patterns = [
            r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b",
            r"\b(\d{4}-\d{2}-\d{2})\b",
            r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b",
            r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            r"\b(tomorrow|today|next week|this week)\b",
        ]

        found_dates = []
        for pattern in date_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            found_dates.extend(matches)

        # Try to parse a date
        event_date = None
        for date_str in found_dates[:3]:  # Try first few matches
            try:
                parsed = date_parser.parse(date_str, fuzzy=True, default=now)
                if parsed > now - timedelta(days=1):  # Not too far in the past
                    event_date = parsed
                    break
            except (ValueError, OverflowError):
                continue

        if event_date:
            # Default to 1 hour duration if no end time found
            start_time = event_date
            end_time = start_time + timedelta(hours=1)

            events.append({
                "email_id": email["id"],
                "subject": email["subject"],
                "from": email["from"],
                "summary": email["subject"][:100],
                "description": f"Extracted from email from {email['from']}\n\n{email['snippet']}",
                "start": start_time,
                "end": end_time,
                "source_snippet": email["snippet"][:200]
            })

    return events


def create_calendar_event(service, event: Dict) -> Optional[str]:
    """Create an event in Google Calendar."""
    try:
        calendar_event = {
            "summary": event["summary"],
            "description": event["description"],
            "start": {
                "dateTime": event["start"].isoformat(),
                "timeZone": str(event["start"].tzinfo) if event["start"].tzinfo else "UTC",
            },
            "end": {
                "dateTime": event["end"].isoformat(),
                "timeZone": str(event["end"].tzinfo) if event["end"].tzinfo else "UTC",
            },
        }

        created = service.events().insert(
            calendarId="primary", body=calendar_event
        ).execute()

        return created.get("htmlLink")
    except HttpError as error:
        console.print(f"[red]Calendar API error: {error}[/red]")
        return None


def display_events(events: List[Dict]):
    """Display potential events in a nice table."""
    if not events:
        console.print("[yellow]No potential events found in recent emails.[/yellow]")
        return

    table = Table(title="Potential Events from Emails")
    table.add_column("#", style="cyan", width=4)
    table.add_column("Summary", style="green")
    table.add_column("When", style="magenta")
    table.add_column("From", style="blue")
    table.add_column("Snippet", style="white")

    for i, event in enumerate(events, 1):
        when = event["start"].strftime("%Y-%m-%d %H:%M")
        table.add_row(
            str(i),
            event["summary"][:50],
            when,
            event["from"][:30],
            event["source_snippet"][:40] + "..."
        )

    console.print(table)


def main():
    console.print("[bold blue]Personal Email & Calendar Assistant[/bold blue]")
    console.print("Authenticating with Google...\n")

    try:
        creds = authenticate()
        gmail = get_gmail_service(creds)
        calendar = get_calendar_service(creds)
        console.print("[green]✓ Connected successfully![/green]\n")
    except Exception as e:
        console.print(f"[red]Authentication failed: {e}[/red]")
        return

    while True:
        console.print("\n[bold]What would you like to do?[/bold]")
        console.print("1. Scan recent emails for events")
        console.print("2. View upcoming calendar events")
        console.print("3. Exit")

        choice = Prompt.ask("Choose an option", choices=["1", "2", "3"], default="1")

        if choice == "1":
            console.print("\n[cyan]Scanning recent emails...[/cyan]")
            emails = fetch_recent_emails(gmail)
            console.print(f"Found {len(emails)} recent emails.")

            events = extract_potential_events(emails)
            display_events(events)

            if events and Confirm.ask("Would you like to create any of these events in your calendar?"):
                indices = Prompt.ask(
                    "Enter event numbers to create (comma-separated, e.g. 1,3)",
                    default="1"
                )
                try:
                    selected = [int(x.strip()) - 1 for x in indices.split(",")]
                    for idx in selected:
                        if 0 <= idx < len(events):
                            link = create_calendar_event(calendar, events[idx])
                            if link:
                                console.print(f"[green]✓ Created event: {link}[/green]")
                            else:
                                console.print(f"[red]Failed to create event {idx + 1}[/red]")
                except ValueError:
                    console.print("[red]Invalid input. Please enter numbers.[/red]")

        elif choice == "2":
            console.print("\n[cyan]Fetching upcoming events...[/cyan]")
            try:
                now = datetime.utcnow().isoformat() + "Z"
                events_result = calendar.events().list(
                    calendarId="primary",
                    timeMin=now,
                    maxResults=10,
                    singleEvents=True,
                    orderBy="startTime"
                ).execute()
                upcoming = events_result.get("items", [])

                if not upcoming:
                    console.print("[yellow]No upcoming events found.[/yellow]")
                else:
                    table = Table(title="Upcoming Calendar Events")
                    table.add_column("When", style="magenta")
                    table.add_column("Summary", style="green")
                    for event in upcoming:
                        start = event["start"].get("dateTime", event["start"].get("date"))
                        table.add_row(start[:16], event.get("summary", "No title"))
                    console.print(table)
            except HttpError as error:
                console.print(f"[red]Error fetching events: {error}[/red]")

        elif choice == "3":
            console.print("[blue]Goodbye! Your calendar is in good hands.[/blue]")
            break


if __name__ == "__main__":
    main()
