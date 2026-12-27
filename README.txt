UCEED CBT MOCK EXAM — SERVER VERSION

What this is:
- A shared-server Flask + SQLite application for a small cohort (around 20).
- Candidate login, admin dashboard, shared response storage, NAT/MSQ/MCQ controls,
  3-hour timer (Part A 2h, Part B 1h), answer-key scoring, Part B manual marks,
  leaderboard and CSV export.
- The uploaded UCEED 2026 paper is included and displayed in the question pane.

Run locally:
1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Run:  python -m venv .venv
4. Activate it:
   Windows: .venv\Scripts\activate
   macOS/Linux: source .venv/bin/activate
5. Run:  pip install -r requirements.txt
6. Run:  python app.py
7. Open http://127.0.0.1:5000

Admin:
- Sign in with code ADMIN (default).
- Set environment variable ADMIN_CODE to change it before hosting.
- Add the candidate codes and names.
- Enter a verified answer key. NAT: number; MSQ: comma-separated letters;
  MCQ: one letter. Unconfigured key questions are not scored.
- Start/reset the exam clock. This clears existing responses and submissions.
- Enter Part B marks /50 per question after manual rubric assessment.

Network use:
- To let 20 devices connect on the same Wi-Fi, run on a computer/server and open
  its LAN IP on each device, allowing inbound TCP port 5000 in the firewall.
- For internet access, deploy behind HTTPS on a trusted hosting provider.
- Set a strong SECRET_KEY and ADMIN_CODE. Do not expose the default admin code.
- SQLite is suitable for a small mock cohort on one server; back up uceed.sqlite3.

Important limitations:
- This is a functional starter, not a certified exam platform.
- The PDF viewer displays the source paper pages; the question palette uses question
  numbers but does not yet extract each question into a separately paginated item.
- Page-to-question mapping is approximate where multiple questions share a page.
- The timer is shared and starts when admin starts the exam; candidates joining later
  see the remaining time. Part B begins after 2 hours.
- No automatic PDF diagram extraction or official answer key is supplied.
- Admin must verify all keys; no correct answers are fabricated.
- Part B drawing assessment is manual, as required by the paper rubric.
- Before a high-stakes sitting, test simultaneous sessions, timer transitions,
  answer persistence, grading edge cases and backups.
