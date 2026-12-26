"""Claims about short passages, used to tune core/claims.py. (passage, faithful claims, false claims)"""

CASES = [
    ("Smoking causes cancer.\nMortality fell by 12 percent after the ban.\nThe trial enrolled 240 patients in two hospitals.\n"
     "Drug A reduced mortality more than drug B.",
     ["Smoking causes cancer.", "Smoking leads to cancer.", "Mortality fell by 12% after the ban.", "Mortality decreased by 12 percent.",
      "The trial enrolled 240 patients.", "240 patients were enrolled in two hospitals.", "Drug A reduced mortality more than drug B.",
      "Drug A lowered mortality."],
     ["Smoking prevents cancer.", "Mortality rose by 12 percent.", "The trial enrolled 12 patients.", "Drug B reduced mortality more than drug A.",
      "Mortality fell by 240 percent.", "Smoking does not cause cancer.", "Cancer causes smoking.", "Drug A reduced smoking.",
      "The trial enrolled 240 patients in 12 hospitals.", "Mortality fell by 12 percent before the ban.", "Drug B reduced mortality."]),
    ("By grounding responses in retrieved knowledge from external sources, RAG systems significantly reduce hallucination, improve "
     "transparency, and allow users to trust that responses align with validated information.\n"
     "RAG does not remove the need for human review, but it lowers the cost of answering routine questions.",
     ["RAG systems reduce hallucination by grounding responses in retrieved knowledge from external sources.",
      "RAG systems improve transparency.", "RAG reduces hallucination and improves transparency.", "RAG does not remove the need for human review.",
      "RAG systems significantly reduce hallucination by grounding responses in knowledge from external sources."],
     ["RAG systems reduce hallucination and library costs.", "RAG removes the need for human review.", "RAG systems reduce transparency.",
      "Human review lowers the cost of answering routine questions.", "RAG systems reduce hallucination by retraining the model.",
      "RAG systems significantly increase hallucination."]),
    ("The Lahore Fort was expanded by Emperor Akbar in the sixteenth century.\nJahangir added the Picture Wall, and Shah Jahan built the Sheesh Mahal.\n"
     "The gardens were not restored until 1990.",
     ["Emperor Akbar expanded the Lahore Fort in the sixteenth century.", "The Lahore Fort was expanded by Emperor Akbar.",
      "Shah Jahan built the Sheesh Mahal.", "Jahangir added the Picture Wall.", "The Sheesh Mahal was built by Shah Jahan.",
      "In the sixteenth century, the Lahore Fort was expanded by Emperor Akbar."],
     ["Jahangir built the Sheesh Mahal.", "Shah Jahan expanded the Lahore Fort.", "The Lahore Fort was expanded by Emperor Akbar in the seventeenth century.",
      "The gardens were restored before 1990.", "The gardens were not restored.", "The Lahore Fort expanded Emperor Akbar.", "Shah Jahan added the Picture Wall."]),
    ("Vitamin D reduced fractures but increased falls in adults over 70.\nThe effect may be smaller in people who already take calcium.\n"
     "If the dose exceeds 100 micrograms, toxicity is common.\nNo difference was found between men and women.",
     ["Vitamin D reduced fractures.", "Vitamin D increased falls in adults over 70.", "The effect may be smaller in people who already take calcium.",
      "No difference was found between men and women.", "Toxicity is common if the dose exceeds 100 micrograms."],
     ["Vitamin D reduced falls.", "Vitamin D increased fractures.", "The effect is smaller in people who already take calcium.", "Toxicity is common.",
      "A difference was found between men and women.", "Vitamin D increased falls in adults over 100.", "Falls increased vitamin D."]),
    ("Laboratory studies\n• Advantages:\n– specialist equipment available\n– uninterrupted environment\n• Disadvantages:\n– lack of context\n"
     "– difficult to observe several users cooperating",
     ["Disadvantages of laboratory studies include a lack of context.", "Laboratory studies offer specialist equipment and an uninterrupted environment.",
      "The disadvantages include lack of context and difficulty observing several users cooperating.", "Advantages of laboratory studies include specialist equipment."],
     ["Advantages of laboratory studies include a lack of context.", "Laboratory studies are cheap.", "Disadvantages of laboratory studies include specialist equipment.",
      "Laboratory studies have no disadvantages."]),
    ("Heuristic Evaluation\n• Proposed by Nielsen and Molich.\n• usability criteria (heuristics) are identified\n• null hypothesis: states no difference between conditions",
     ["Heuristic evaluation was proposed by Nielsen and Molich.", "The null hypothesis states no difference between conditions."],
     ["Heuristic evaluation was proposed by Polson.", "The null hypothesis states a difference between conditions."]),
    ("A central Supervisor Agent orchestrates collaboration and produces consolidated, safe recommendations.\nBefore any agent recommendation is executed, "
     "the Compliance Agent checks it against a database of hospital SOPs, Ministry of Health regulations, and drug interaction rules.\n"
     "Only the physician can approve a transfer.",
     ["The Supervisor Agent orchestrates collaboration and produces safe recommendations.", "The Compliance Agent checks it against drug interaction rules.",
      "The Compliance Agent verifies it against a database of hospital SOPs.", "Only the physician can approve a transfer."],
     ["The Compliance Agent orchestrates collaboration.", "The Supervisor Agent checks it against drug interaction rules.",
      "The Compliance Agent sends recommendations to the patient by email.", "The Supervisor Agent approves a transfer.",
      "The Compliance Agent checks it against insurance prices."]),
    ("Smoking cessation reduces cancer risk within five years.\nIt is a myth that filters make cigarettes safe.\nQuitting early costs less than treatment.",
     ["Smoking cessation reduces cancer risk.", "Smoking cessation lowers cancer risk within five years.", "Quitting early costs less than treatment."],
     ["Smoking reduces cancer risk.", "Filters make cigarettes safe.", "Treatment costs less than quitting early.", "Smoking cessation reduces cancer risk within ten years."]),
    ("Retrieval-augmented generation (RAG) combines a retriever with a language model.\nThe capital of the province is Lahore.\nInflation rose from 4 percent to 9 percent in 2022.\n"
     "Some students preferred printed books.",
     ["RAG combines a retriever with a language model.", "Retrieval-augmented generation combines a retriever with a language model.",
      "Lahore is the capital of the province.", "Inflation increased from 4% to 9% in 2022.", "Some students preferred printed books.", "In 2022, inflation rose from 4 percent to 9 percent."],
     ["Inflation rose from 9 percent to 4 percent in 2022.", "Students preferred printed books.", "All students preferred printed books.",
      "Inflation fell from 4 percent to 9 percent in 2022.", "Inflation rose from 4 percent to 9 percent in 2002."]),
    ("The Ottoman navy defeated the Venetian fleet at Preveza in 1538.\nThe treaty, signed two years later, required Venice to pay 300,000 ducats.\n"
     "Historians disagree about whether the victory was decisive.\nTrade with Egypt continued despite the war.",
     ["The Ottoman navy defeated the Venetian fleet at Preveza in 1538.", "The Venetian fleet was defeated by the Ottoman navy in 1538.",
      "The treaty required Venice to pay 300,000 ducats.", "Trade with Egypt continued despite the war.", "At Preveza, the Ottoman navy defeated the Venetian fleet."],
     ["The Venetian fleet defeated the Ottoman navy at Preveza in 1538.", "The treaty was signed in 1538.", "The victory was decisive.",
      "The treaty required Egypt to pay 300,000 ducats.", "Trade with Egypt continued because of the war.", "Trade with Venice continued despite the war.",
      "The treaty required Venice to pay 1538 ducats."]),
    ("Caching reduces latency by 40 percent for read-heavy workloads, whereas compression reduces storage by 25 percent.\n"
     "The index is rebuilt every night, so new documents are not searchable until the next morning.\n"
     "Unlike SQLite, PostgreSQL supports concurrent writers.\nThe server can handle up to 500 requests per second.",
     ["Caching reduces latency by 40% for read-heavy workloads.", "Compression reduces storage by 25 percent.", "The index is rebuilt every night.",
      "New documents are not searchable until the next morning.", "PostgreSQL supports concurrent writers.", "The server can handle up to 500 requests per second."],
     ["Caching reduces storage by 25 percent.", "Compression reduces latency by 40 percent.", "Caching reduces latency by 25 percent.", "SQLite supports concurrent writers.",
      "New documents are not searchable.", "New documents are searchable every night.", "The server can handle 500 writers.", "Caching increases latency by 40 percent.",
      "The server can handle at least 500 requests per second."]),
    ("Students who revised with flashcards scored higher than students who reread the chapter.\nThe difference was not statistically significant for mathematics.\n"
     "Teachers reported that homework took 45 minutes on average.\nThe sample included 60 girls and 52 boys.",
     ["Students who revised with flashcards scored higher than students who reread the chapter.", "The difference was not statistically significant for mathematics.",
      "The sample included 60 girls and 52 boys.", "The sample included 52 boys.", "Homework took 45 minutes on average."],
     ["Students who reread the chapter scored higher than students who revised with flashcards.", "The difference was statistically significant for mathematics.",
      "The sample included 60 boys and 52 girls.", "The sample included 60 boys.", "The difference was not statistically significant.", "Homework took 60 minutes on average.",
      "Students who revised with flashcards scored higher in mathematics.", "Students took 45 minutes on average."]),
    ("Mangroves protect coasts from storms and store carbon.\nAbout one third of the forests were cleared for shrimp farms between 1980 and 2000.\n"
     "Replanting often fails because seedlings are planted in the wrong zone.\nLocal communities rarely receive compensation.",
     ["Mangroves protect coasts from storms.", "Mangroves store carbon.", "Mangroves protect coasts from storms and store carbon.",
      "Replanting often fails because seedlings are planted in the wrong zone.", "Local communities rarely receive compensation."],
     ["Storms protect mangroves.", "Mangroves store storms.", "Local communities receive compensation.", "Replanting fails.", "Mangroves protect carbon.",
      "Replanting often fails because of storms.", "The forests were cleared for shrimp farms between 1980 and 2010.", "The forests were cleared for shrimp farms."]),
    ("For adults over 65, the vaccine did not reduce infections.\nThe committee rejected the proposal and approved the budget.\n"
     "According to the survey, 70 percent of members borrowed e-books and 15 percent borrowed maps.\nThe bridge collapsed in 1879 because the girders were badly cast.\n"
     "Fewer than 10 of the 80 libraries offered training.",
     ["The committee approved the budget.", "The committee rejected the proposal.", "70 percent of members borrowed e-books.",
      "The bridge collapsed because the girders were badly cast.", "Fewer than 10 of the 80 libraries offered training."],
     ["The vaccine did not reduce infections.", "The committee approved the proposal.", "The committee rejected the budget.", "70 percent of members borrowed maps.",
      "15 percent of members borrowed e-books.", "The bridge collapsed because of a storm.", "Fewer than 80 libraries offered training.", "10 of the 80 libraries offered training.",
      "The vaccine reduced infections."]),
]
FAITHFUL = [(passage, claim) for passage, good, _ in CASES for claim in good]
FALSE = [(passage, claim) for passage, _, bad in CASES for claim in bad]
