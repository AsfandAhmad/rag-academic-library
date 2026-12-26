"""Labelled cases for the topic check: families of neighbouring subjects.

Each (question, passage) is on topic for its own subject and off topic for the others in its family.
A passage is either text or (pdf, page, words it contains), read from the real PDFs in Backend/storage.
Many passages never name their subject, because real ones often do not.
TUNE was used to choose the method and its numbers. HELD_OUT was only measured.
"""

TUNE = {
    "medicine": {
        "Diabetes treatment": [
            ("How is type 2 diabetes treated?", "Metformin is the first medicine for type 2 diabetes. Patients are also advised to lose weight and exercise every day."),
            ("When is insulin added?", "Insulin is added when blood glucose stays high after three months of tablets. The dose is adjusted from fasting readings."),
            ("Which test shows long-term control?", "The HbA1c test reflects average glucose over about three months. A target below 7 percent suits most adults."),
        ],
        "Malaria": [
            ("How is malaria treated?", "Malaria is treated with artemisinin-based combination therapy for three days. Severe cases receive intravenous artesunate."),
            ("How can people avoid being infected at night?", "Sleeping under insecticide-treated nets prevents most bites, because Anopheles mosquitoes feed after dark."),
            ("Which parasite is the most dangerous?", "Plasmodium falciparum causes most deaths. It blocks small blood vessels in the brain and other organs."),
        ],
        "Asthma": [
            ("What relieves a sudden attack?", "A short-acting bronchodilator inhaler opens the airways within minutes. A spacer helps more of the dose reach the lungs."),
            ("What triggers asthma symptoms?", "Dust mites, pollen, cold air and tobacco smoke commonly trigger asthma. Keeping a diary helps patients find their own triggers."),
            ("Why are steroid inhalers taken daily?", "Inhaled corticosteroids calm inflammation in the bronchial tubes, so they work only when used every day."),
        ],
    },
    "web": {
        "JavaScript": [
            ("What is the difference between == and ===?", ("*Syslab*", 4, "type coercion")),
            ("What is the difference between null and undefined?", ("*Syslab*", 4, "declared but not assigned")),
            ("What does var do differently from let and const?", ("*Syslab*", 4, "function-scoped")),
        ],
        "HTML and CSS": [
            ("What defines the structure of a web page?", ("*Syslab*", 3, "HyperText Markup Language")),
            ("What is the difference between block, inline and inline-block?", ("*Syslab*", 3, "takes full width")),
            ("How are two-dimensional layouts made?", ("*Syslab*", 3, "grid-template-columns, grid-template-rows")),
        ],
        "Databases": [
            ("What is an index and why does it matter?", ("*Syslab*", 8, "B-Tree")),
            ("When should I use MongoDB?", ("*Syslab*", 8, "Horizontally scalable")),
            ("What is SQL best for?", ("*Syslab*", 8, "ACID compliant")),
        ],
        "Git version control": [
            ("What does rebase do?", ("*Syslab*", 9, "Rebase rewrites")),
            ("What is a pull request?", ("*Syslab*", 9, "merge a feature branch")),
            ("Which command stages my changes?", ("*Syslab*", 9, "Stage and commit")),
        ],
    },
    "history": {
        "Ancient Egypt": [
            ("Why were bodies mummified?", "Priests removed the organs and dried the body with natron for forty days, because the soul needed the body after death."),
            ("Why did farmers depend on the Nile?", "Each summer the Nile flooded and left dark, fertile silt on the fields. Grain was stored for years of low water."),
            ("Who built the Great Pyramid?", "The Great Pyramid at Giza was built for the pharaoh Khufu by paid workers who lived in a town beside the site."),
        ],
        "The Roman Empire": [
            ("Why did Rome build so many roads?", "Paved roads let the legions march quickly between provinces and carried taxes and mail back to the capital."),
            ("Who was the first emperor?", "Octavian took the name Augustus in 27 BC and ruled as the first emperor while keeping the Senate in place."),
            ("How did cities get clean water?", "Aqueducts brought spring water over long distances on stone arches. It fed baths, fountains and private houses."),
        ],
        "The Ottoman Empire": [
            ("When was Constantinople taken?", "Mehmed II captured Constantinople in 1453 after a siege of 53 days, using very large bronze cannon."),
            ("Who were the Janissaries?", "The Janissaries were an elite infantry corps recruited as boys from Christian families and paid directly by the sultan."),
            ("How were religious communities governed?", "Under the millet system each religious community ran its own courts and schools and paid taxes to the Porte."),
        ],
    },
    "nature": {
        "Climate change": [
            ("Why are average temperatures rising?", "Burning coal, oil and gas adds carbon dioxide to the air, which traps heat that would otherwise escape to space."),
            ("What happens to the ice sheets?", "Greenland loses about 270 billion tonnes of ice a year. The meltwater raises sea level and slows ocean currents."),
            ("How can countries cut emissions?", "A carbon price makes polluters pay for each tonne they release. The income can fund public transport and insulation."),
        ],
        "Earthquakes": [
            ("What causes the ground to shake?", "Stress builds along a fault until the rock slips. The energy released travels outward as seismic waves."),
            ("How is the size of an earthquake measured?", "The moment magnitude scale is based on the area of the fault that slipped and how far it moved."),
            ("How can buildings be made safer?", "Rubber bearings under the foundation let a building sway gently, and steel bracing stops the walls from collapsing."),
        ],
        "Marine animals": [
            ("How do whales find food in the dark?", "Sperm whales send out clicks and listen for the echoes, which lets them hunt squid a kilometre below the surface."),
            ("Why do corals need algae?", "Tiny algae live inside coral tissue and give it sugars made from sunlight in exchange for shelter."),
            ("How do octopuses hide?", "Pigment cells in the skin expand and shrink within a second, so an octopus can match the colour of the rock behind it."),
        ],
    },
}

HELD_OUT = {
    "design studies": {
        "Questionnaires and interviews": [
            ("What are the advantages of interviews?", ("*chap-09*", 34, "informal, subjective")),
            ("Why are questionnaires less flexible?", ("*chap-09*", 35, "less flexible")),
            ("Which styles of question can be used?", ("*chap-09*", 36, "open-ended")),
        ],
        "Eye tracking and body measurements": [
            ("What does eye movement show?", ("*chap-09*", 38, "cognitive processing")),
            ("How can emotional response be measured?", ("*chap-09*", 39, "emotional response")),
        ],
        "Statistics and experiments": [
            ("What is a null hypothesis?", ("*chap-09*", 16, "null hypothesis")),
            ("What is the difference between parametric and non-parametric tests?", ("*chap-09*", 19, "assume normal distribution")),
            ("What is an independent variable?", ("*chap-09*", 15, "independent variable")),
        ],
    },
    "library technology": {
        "Retrieval-augmented generation": [
            ("What is retrieval augmented generation?", ("*RetrievalAug*", 5, "What is Retrieval")),
            ("How is the model fine-tuned for libraries?", ("*RetrievalAug*", 11, "Fine-tuning RAG models")),
            ("How are academic resources indexed?", ("*RetrievalAug*", 10, "Indexing Academic Resources")),
        ],
        "Copyright law": [
            ("What if the original creator is not credited?", ("*RetrievalAug*", 19, "does not provide attribution")),
            ("How long does protection last?", "Protection normally lasts for the life of the author plus seventy years. After that the work enters the public domain."),
            ("Can a teacher copy a chapter for students?", "Fair use may allow a teacher to copy a short extract for a class, but not a whole textbook."),
        ],
        "Machine translation": [
            ("How is translation quality scored?", "BLEU compares the system's output with human reference translations by counting matching word sequences."),
            ("Why are rare languages harder?", "Few parallel texts exist for languages such as Balochi, so systems first translate back and forth to create training pairs."),
            ("What came before neural systems?", "Phrase-based systems looked up word groups in large tables and used a language model to order them in the target language."),
        ],
    },
    "hospital": {
        "Medical imaging": [
            ("Which model analyses X-rays?", ("*Smart_Hosp*", 4, "Vision Transformer")),
            ("How do MRI scanners make a picture?", "A strong magnet lines up hydrogen atoms in the body. Radio pulses disturb them, and their signals are turned into slices."),
            ("Why is contrast dye used?", "Iodine dye absorbs more radiation than soft tissue, so blood vessels stand out clearly on a CT scan."),
        ],
        "Vaccination": [
            ("How do vaccines give immunity?", "A vaccine shows the immune system a harmless piece of a germ. Memory cells then respond quickly to the real infection."),
            ("Why are some doses repeated?", "Protection fades over time, so a booster some years later raises antibody levels again."),
            ("What is herd immunity?", "When about 95 percent of children are immunised against measles, the virus cannot spread to those who are not."),
        ],
        "Mental health": [
            ("What helps people with depression?", "Cognitive behavioural therapy teaches people to notice and question negative thoughts. It works about as well as tablets for mild cases."),
            ("Why do students feel anxious before exams?", "Worry about results raises stress hormones and disturbs sleep, which then makes it harder to concentrate."),
            ("How can friends help?", "Listening without judging and gently suggesting a counsellor are the most useful things a friend can do."),
        ],
    },
    "money": {
        "Blockchain and cryptocurrency": [
            ("How does Bitcoin mining work?", "Miners compete to find a number that gives a block a hash below the target. The winner adds the block and earns new coins."),
            ("What is a smart contract?", "A smart contract is a program stored on a distributed ledger. It runs by itself when the agreed conditions are met."),
            ("Why does proof of stake use less power?", "Validators lock up coins instead of solving puzzles, so the network needs a tiny fraction of the electricity."),
        ],
        "Inflation and interest rates": [
            ("Why do prices rise?", "Prices rise when demand grows faster than supply, or when wages and fuel become more expensive for firms."),
            ("What does a central bank do about it?", "The central bank raises its policy rate, so loans cost more, people spend less and prices settle."),
            ("Who loses when money loses value?", "Savers and pensioners on fixed incomes lose buying power, while people who owe money repay it in cheaper notes."),
        ],
        "Islamic banking": [
            ("Why is interest not charged?", "Riba is forbidden, so the bank earns a return by trading or sharing risk rather than lending at interest."),
            ("How does a murabaha sale work?", "The bank buys the goods and sells them to the customer at an agreed mark-up, paid in instalments."),
            ("Who checks that products are allowed?", "A board of Sharia scholars reviews each contract before it is offered and audits it every year."),
        ],
    },
    "energy": {
        "Solar power": [
            ("How do panels make electricity?", "Light knocks electrons loose in silicon cells, which produces a direct current. An inverter turns it into mains supply."),
            ("How much is lost to dust?", "Dust can cut output by a fifth in dry regions, so panels are cleaned every few weeks."),
            ("Which angle is best?", "Panels should face south in the northern hemisphere and tilt at roughly the latitude of the site."),
        ],
        "Nuclear energy": [
            ("What happens inside a reactor?", "Neutrons split uranium nuclei, which releases heat and more neutrons. Control rods absorb some of them to keep it steady."),
            ("Where does spent fuel go?", "Spent fuel cools in deep water for several years and is then sealed in steel and concrete casks."),
            ("What went wrong at Chernobyl?", "During a safety test the power surged, the core overheated and an explosion released radioactive material."),
        ],
        "Wind turbines": [
            ("Why are the blades so long?", "Longer blades sweep a larger area, and the energy caught grows with the square of their length."),
            ("Why are they built at sea?", "Wind over the sea is stronger and steadier than on land, although foundations and cables cost more."),
            ("What does the gearbox do?", "The gearbox turns the slow rotation of the rotor into the fast spin that the generator needs."),
        ],
    },
}


def load(families):
    """-> [(topic, question, passage, on_topic)]"""
    return [
        (topic, question, _text(passage), topic == own)
        for subjects in families.values()
        for topic in subjects
        for own, cases in subjects.items()
        for question, passage in cases
    ]


_chunks = {}


def _text(passage):
    if isinstance(passage, str):
        return passage
    from pathlib import Path
    from routes.upload import build_chunks, extract_text_from_pdf

    pattern, page, words = passage
    if pattern not in _chunks:
        path = next((Path(__file__).resolve().parents[1] / "storage").glob(f"{pattern}.pdf"))
        _chunks[pattern] = build_chunks(extract_text_from_pdf(path.read_bytes())[0], 1, 1)
    return next(c["text"] for c in _chunks[pattern]
                if c["metadata"]["page"] == page and words in " ".join(c["text"].split()))
