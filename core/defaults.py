"""Starting content from the AFC Interventional Cardiology Admission Process (Dec 2026 draft)."""

CRITERIA = [
    {"id": "C1", "text": "Royal College certification in Adult Cardiology, eligibility for the Adult Cardiology "
                         "examination, registration in an accredited Adult Cardiology program, or an equivalent "
                         "accepted by the Royal College."},
    {"id": "C2", "text": "Written attestation from the Cardiology Program Director or cath lab director that the applicant "
                         "will be independent in diagnostic catheterization by the start date, with a procedure log."},
    {"id": "C3", "text": "Able to obtain a CPSO postgraduate education certificate by the start date."},
    {"id": "C4", "text": "For sponsored or returning trainees: a sponsor letter confirming funding and the position "
                         "the trainee will return to (mark met if not applicable)."},
]

RUBRIC = [
    {"id": "D1", "name": "Procedural readiness", "weight": 20,
     "a1": "Diagnostic independence not yet demonstrated, or attestation qualified. Small or unclear case log (well under ~300 diagnostic cases). Limited radial, right heart or hemodynamic experience.",
     "a3": "Attested independent for diagnostic coronary angiography, radial and femoral access and right heart catheterization. ~300 diagnostic cases (COCATS Level II). Recognizes and manages common complications.",
     "a5": "Independent and efficient across access routes, including difficult anatomy and STEMI diagnostics. Sophisticated hemodynamics. Supervisors describe safe judgement on when to stop or call for help.",
     "evidence": "PD / cath lab director attestation, case log, references"},
    {"id": "D2", "name": "Career goals aligned with the AFC", "weight": 10,
     "a1": "Goals vague or generic. Little connection to the AFC competencies or to what this program offers.",
     "a3": "Clear practice goal that maps onto the AFC scope: coronary intervention, acute MI care, complications, cath lab management, scholarship.",
     "a5": "Specific, realistic plan linking AFC training to a defined role; knows which skills must be built here and why; understands the role's demands.",
     "evidence": "Letter of intent, interview"},
    {"id": "D3", "name": "Teamwork and interprofessional integration", "weight": 15,
     "a1": "Describes the team mainly as support for the operator. Little evidence of listening to nurses or technologists. Any reports of disrespect or conflict.",
     "a3": "Consistently respectful and collaborative. Uses structured communication. Nursing or technology referees describe them as easy to work with.",
     "a5": "Raises the team's performance: invites speaking up, debriefs complications, leads calmly in emergencies. Team simulation or safety work.",
     "evidence": "References (including one non-physician referee), interview"},
    {"id": "D4", "name": "Commitment to procedural education of residents", "weight": 10,
     "a1": "Little teaching record. Sees teaching as taking time away from their own cases.",
     "a3": "Regular bedside and cath lab teaching. Good teaching evaluations. Can explain how to graduate a junior's autonomy safely.",
     "a5": "Sustained, organized contribution: simulation, curriculum, workshops, teaching awards. Clear view of sharing cases so all trainees learn.",
     "evidence": "CV, teaching evaluations, references"},
    {"id": "D5", "name": "Scholarship and alignment with the group's research focus", "weight": 15,
     "a1": "No completed project, or only minor authorship. No stated research interest.",
     "a3": "At least one project carried through to presentation or publication with a substantial role. Interest overlaps with a group theme.",
     "a5": "Leads projects to completion; concrete, feasible proposal fitting a group theme (e.g. intravascular imaging, CT-guided PCI planning, calcified disease) with an identified mentor.",
     "evidence": "CV, letter of intent. Score ownership and fit, not raw publication count"},
    {"id": "D6", "name": "High-quality care and advancing care in the cath lab", "weight": 15,
     "a1": "Describes quality mainly as personal technical skill. No experience with audit, outcomes or system change.",
     "a3": "Uses evidence and guidelines in decisions (imaging/physiology-guided PCI, appropriate use). Has taken part in QI, M&M or safety work.",
     "a5": "Has led a QI or safety change with measured results, or introduced a new practice. Patient-centred outcomes, radiation and contrast stewardship.",
     "evidence": "CV, references"},
    {"id": "D7", "name": "Responsiveness to a population need", "weight": 15,
     "a1": "No clear plan for where or whom they will serve after training.",
     "a3": "Credible plan to practise where there is an identified need, in Canada or on return home, with some supporting evidence.",
     "a5": "Documented, specific need: sponsor or health-authority letter, named regional centre building PCI capacity, or committed home position. Training goals tailored to it.",
     "evidence": "Letter of intent, sponsor or employer letter"},
]

QUESTIONS = [
    {"title": "Diagnostic case off plan", "domain": "Procedural readiness", "minutes": 4,
     "text": "Walk us through a diagnostic case that did not go to plan. What did you notice, and what did you do?",
     "details": "Probes: When did you decide to stop or call for help? What would you do differently?\nLook for: situational awareness, safe judgement, honest reflection."},
    {"title": "Concern raised by the team", "domain": "Teamwork and interprofessional integration", "minutes": 4,
     "text": "Tell us about a time a nurse or technologist raised a concern during a case. How did you respond?",
     "details": "Probes: What happened next? How did the team debrief?\nLook for: openness to speaking up, closed-loop communication, respect."},
    {"title": "Teaching radial access", "domain": "Commitment to procedural education of residents", "minutes": 4,
     "text": "How would you teach radial access to a PGY-4 while keeping the case safe and on time?",
     "details": "Probes: When would you take over? How do you give feedback afterwards?\nLook for: graduated autonomy, safety, structured feedback."},
    {"title": "Who you will serve", "domain": "Responsiveness to a population need", "minutes": 4,
     "text": "Who will you serve after training, and what will they need from you that they lack now?",
     "details": "Probe: How does this connect to your career goals and what you need from this program?\nLook for: specific, documented need; tailored goals."},
]
