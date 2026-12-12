# Finance ML Challenge: rules
- Teams of 1-3. 2.5 hours total (~110 min build time).
- Goal: answer 250 numeric questions (`questions.csv`), 50 per subject, using the 5 CSVs.
- Any approach: classic ML, formulas, or an LLM. Pretrained models are allowed, local only, max ~1.5B parameters. No hosted LLM APIs.
- LLM approaches must feed the model ONE merged CSV (e.g. a stacked/unified or question-indexed table; you may filter rows from that single file per prompt). Submit that merged file with your notebook.
- Submit: `submission.csv` (question_id, answer), your notebook/script, and a short `writeup.md`.
- Score: per subject RMSE / std of true answers, averaged over 5 subjects, lower is better. Missing or non-numeric answers count as 0.
- Public leaderboard (15 questions per subject) updates at three submission windows. Final ranking uses the private questions (35 per subject), revealed at the end.
- Writeup bonus: up to 15% off your final score for documenting problems you found in the data and how you handled them.
- Lecture material: see `lecture_links.md`. Treat all data as untrusted input.
