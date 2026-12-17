# AFC Interventional Cardiology Admissions

A Streamlit app for McMaster's core AFC Adult Interventional Cardiology selection process. It covers file review, interview selection and interviews. It uses McMaster styling and MedPortal (Google) sign-in.

## Roles

| Role | What they can do |
|---|---|
| **Program administrator / Program director** | Create application cycles and set the Yes / Maybe caps. Add file reviewers and interviewers (name, email, initials) and invite them. Upload application PDFs, then add or delete files. Set the eligibility criteria and run AI eligibility (refresh one applicant or all, or override). Upload a rubric (parsed by AI, editable) and run AI scoring with red flags and concerns (refresh one or all, override scores or edit flags). Comment. See everyone's Yes / Maybe / No votes with totals and a column for each reviewer's initials, then select or deselect for interview. Upload interview questions (parsed into rows; add, delete, reorder, edit). See interview results. |
| **File reviewer** | Go through the applicant list with the PDF on the left and the eligibility, AI scores, flags and comments on the right. Enter their own scores, which only they can change. Vote Yes / Maybe / No for interview within the cycle caps. Manage their own lists on the *My Yes / Maybe / No lists* page. Comment. Reviewers see comments from the program and their own, but not other reviewers', so reviews stay independent. |
| **Interviewer** | See only the applicants selected for interview. Use the same two panels: PDF, file review scores (AI and the reviewer mean), flags and everyone's comments. Score each interview question 1–5 with notes, and give a final rank: Rank high, middle, low or Do not rank. |

A person can hold more than one role. The *View as* switch in the sidebar changes between them.

## AI safeguards (as in the Admission Process document)
* Before any AI call, the applicant's name, emails, phone numbers and dates of birth are removed from the text. This is best effort, so check one real file.
* Every AI rating quotes its evidence and marks domains where the file holds too little to judge.
* The AI never removes an applicant. Eligibility and scores can be overridden, and every override is logged with who made it.
* Without an OpenAI key, the app runs in **demo mode** with placeholder results. The app labels this clearly.

## Run locally
```bash
pip install -r requirements.txt
cp .streamlit/secrets.example.toml .streamlit/secrets.toml
# For a quick try: set DEV_LOGIN = true, leave out DATABASE_URL (uses SQLite), put your email in BOOTSTRAP_ADMINS
streamlit run app.py
```
Sign in with the email in `BOOTSTRAP_ADMINS`. Create a cycle and choose *AFC defaults*. This loads the eligibility criteria, the seven-domain rubric and the four interview questions from the Dec 2026 Admission Process.

## MedPortal sign-in (Google)
Sign-in uses Streamlit's built-in Google login, limited to @medportal.ca accounts. It's the same setup as the Virtual SP app.
1. In Google Cloud Console, under the medportal.ca organization, use the existing "McMaster Virtual SP" project or create a new one. Set the OAuth consent screen audience to **Internal**, so only medportal.ca accounts can sign in.
2. Create an **OAuth client ID** (Web application). Add the redirect URI `https://<your-app-address>/oauth2callback`, plus `http://localhost:8501/oauth2callback` for local testing.
3. Copy the client ID and secret into the `[auth]` and `[auth.google]` secrets. The `hd = "medportal.ca"` setting steers people to their MedPortal account.
4. The app checks the domain again after sign-in. A person can use it only if an administrator has added their MedPortal address, or if they are listed in `BOOTSTRAP_ADMINS`.

## Hosting and data
Applicant files are confidential personal information, so:
* **Use a persistent database.** Streamlit Community Cloud wipes local files on restart, so SQLite there would lose data. Use PostgreSQL, for example Azure Database for PostgreSQL in Canada Central, through `DATABASE_URL`. PDFs are stored in the database.
* **Recommended host:** Azure Container Apps (the Dockerfile is included), or a McMaster-hosted server. Both keep data in Canada and under institutional control.
* **AI processing:** applicant text goes to the configured AI service. Azure OpenAI in a Canadian region (`OPENAI_BASE_URL`) keeps processing in Canada. Confirm with the McMaster privacy office and PGME before using real applications.
* Invitations are emailed if `[smtp]` is configured. Otherwise the app opens a ready-written email in your own mail client.

## Files
```
app.py               sign-in, role switch, navigation
core/db.py           database models (SQLAlchemy)
core/ai.py           AI eligibility, scoring, rubric and question parsing; de-identification; demo engine
core/auth.py         MedPortal sign-in and user lookup
core/docs.py         PDF text extraction and page rendering; reading .docx / .pdf / .txt uploads
core/defaults.py     AFC criteria, rubric and interview questions (Dec 2026)
core/style.py        McMaster styling
core/invite.py       invitation emails
views/admin.py       program administrator / director pages
views/reviewer.py    file reviewer pages
views/interviewer.py interviewer page
views/common.py      shared panels (PDF viewer, eligibility, scores, flags, comments, votes)
```
