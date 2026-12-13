"""Leksikon dan penanda gaya yang dipakai analisis heuristik.

Semua bobot bersifat relatif: satu kemunculan frasa menambah bobot tertentu
ke kepadatan "AI-slop" sebuah dokumen. Bobot lebih tinggi = penanda lebih kuat.
"""

# term -> (weight, category, reason)
SLOP_PHRASES: dict[str, tuple[int, str, str]] = {
    # --- kosakata khas LLM ---
    "delve": (5, "kosakata", "'delve' sangat khas output LLM"),
    "delving": (5, "kosakata", "varian 'delve' yang khas LLM"),
    "tapestry": (6, "kosakata", "metafora 'tapestry' klise AI"),
    "realm": (4, "kosakata", "'realm' klise AI"),
    "landscape": (3, "kosakata", "'landscape' dipakai berlebihan oleh AI"),
    "ever-evolving": (5, "klise", "klise 'ever-evolving'"),
    "ever-changing": (4, "klise", "klise 'ever-changing'"),
    "leverage": (4, "kosakata", "'leverage' khas bahasa korporat AI"),
    "robust": (3, "kosakata", "'robust' khas AI"),
    "seamless": (4, "kosakata", "'seamless' khas AI"),
    "seamlessly": (4, "kosakata", "'seamlessly' khas AI"),
    "pivotal": (4, "kosakata", "'pivotal' khas AI"),
    "underscore": (3, "kosakata", "'underscore' khas AI"),
    "underscores": (3, "kosakata", "'underscores' khas AI"),
    "foster": (3, "kosakata", "'foster' khas AI"),
    "fostering": (3, "kosakata", "'fostering' khas AI"),
    "navigate": (3, "kosakata", "'navigate' khas AI"),
    "navigating": (3, "kosakata", "'navigating' khas AI"),
    "embark": (4, "kosakata", "'embark' khas AI"),
    "testament": (5, "kosakata", "'testament' klise AI"),
    "crucial": (3, "kosakata", "'crucial' khas AI"),
    "vital role": (4, "klise", "frase 'vital role' klise AI"),
    "crucial role": (4, "klise", "frase 'crucial role' klise AI"),
    "game-changer": (5, "klise", "'game-changer' klise AI"),
    "unlock": (3, "kosakata", "'unlock' khas AI"),
    "unlocking": (3, "kosakata", "'unlocking' khas AI"),
    "elevate": (4, "kosakata", "'elevate' khas AI"),
    "harness": (3, "kosakata", "'harness' khas AI"),
    "harnessing": (3, "kosakata", "'harnessing' khas AI"),
    "holistic": (4, "kosakata", "'holistic' khas AI"),
    "paradigm": (4, "kosakata", "'paradigm' khas AI"),
    "synergy": (5, "kosakata", "'synergy' klise korporat AI"),
    "meticulous": (4, "kosakata", "'meticulous' khas AI"),
    "intricate": (4, "kosakata", "'intricate' khas AI"),
    "multifaceted": (5, "kosakata", "'multifaceted' khas AI"),
    "myriad": (5, "kosakata", "'myriad' khas AI"),
    "plethora": (5, "kosakata", "'plethora' khas AI"),
    "quintessential": (6, "kosakata", "'quintessential' klise AI"),
    "paramount": (4, "kosakata", "'paramount' khas AI"),
    "cutting-edge": (3, "klise", "'cutting-edge' klise"),
    "state-of-the-art": (3, "klise", "'state-of-the-art' klise"),
    "profound": (2, "kosakata", "'profound' khas AI"),
    "vibrant": (3, "kosakata", "'vibrant' khas AI"),
    "bustling": (4, "kosakata", "'bustling' khas AI"),
    "nuanced": (3, "kosakata", "'nuanced' khas AI"),
    "transformative": (4, "kosakata", "'transformative' khas AI"),
    "empower": (3, "kosakata", "'empower' khas AI"),
    "empowering": (3, "kosakata", "'empowering' khas AI"),
    "boasts": (3, "kosakata", "'boasts' khas AI"),
    "boasting": (3, "kosakata", "'boasting' khas AI"),
    "proven": (2, "kosakata", "'proven' klise marketing"),

    # --- frasa pembuka / klise ---
    "in today's fast-paced world": (7, "klise", "pembuka klise AI"),
    "in the ever-evolving landscape": (7, "klise", "pembuka klise AI"),
    "in the rapidly evolving": (6, "klise", "pembuka klise AI"),
    "it's worth noting": (5, "klise", "frasa pengisi khas AI"),
    "it is worth noting": (5, "klise", "frasa pengisi khas AI"),
    "it's important to note": (5, "klise", "frasa pengisi khas AI"),
    "it is important to note": (5, "klise", "frasa pengisi khas AI"),
    "needless to say": (3, "klise", "frasa klise"),
    "at the end of the day": (3, "klise", "frasa klise"),
    "in conclusion": (4, "klise", "penutup khas AI"),
    "in summary": (3, "klise", "penutup khas AI"),
    "let's dive": (6, "klise", "pembuka khas chatbot AI"),
    "let's break": (5, "klise", "pembuka khas chatbot AI"),
    "here's the thing": (4, "klise", "pembuka khas chatbot AI"),
    "dive into": (4, "klise", "frasa khas AI"),
    "deep dive": (5, "klise", "frasa khas AI"),
    "double-edged sword": (4, "klise", "metafora klise"),
    "a testament to": (5, "klise", "frase klise AI"),
    "plays a crucial role": (5, "klise", "frase klise AI"),
    "plays a vital role": (5, "klise", "frase klise AI"),
    "serves as": (2, "kosakata", "'serves as' khas tulisan AI"),
    "stands as": (3, "kosakata", "'stands as' khas tulisan AI"),
    "is more than just": (4, "klise", "frase klise AI"),
    "whether you're": (5, "klise", "pola khas AI"),
    "not only": (2, "struktur", "pola 'not only... but also' khas AI"),
    "but also": (2, "struktur", "pola 'not only... but also' khas AI"),

    # --- transisi berlebihan ---
    "furthermore": (4, "transisi", "transisi formal berlebihan"),
    "moreover": (4, "transisi", "transisi formal berlebihan"),
    "additionally": (3, "transisi", "transisi formal berlebihan"),
    "in addition": (2, "transisi", "transisi formal"),
    "consequently": (3, "transisi", "transisi formal berlebihan"),
    "subsequently": (3, "transisi", "transisi formal berlebihan"),
    "nevertheless": (3, "transisi", "transisi formal berlebihan"),
    "nonetheless": (3, "transisi", "transisi formal berlebihan"),
    "therefore": (2, "transisi", "transisi formal"),
    "thus": (2, "transisi", "transisi formal"),
    "ultimately": (3, "transisi", "transisi formal berlebihan"),
    "notably": (3, "transisi", "transisi formal berlebihan"),
    "importantly": (3, "transisi", "transisi formal berlebihan"),

    # --- klise & kosakata khas LLM dalam Bahasa Indonesia ---
    "dalam era digital": (6, "klise", "pembuka klise AI"),
    "di era digital": (6, "klise", "pembuka klise AI"),
    "yang terus berkembang": (5, "klise", "frase klise AI"),
    "penting untuk dicatat": (5, "klise", "frasa pengisi khas AI"),
    "perlu dicatat bahwa": (5, "klise", "frasa pengisi khas AI"),
    "tak dapat dipungkiri": (5, "klise", "frase klise AI"),
    "mari kita": (5, "klise", "ajakan khas chatbot AI"),
    "menyelami": (5, "kosakata", "'menyelami' khas AI"),
    "selami": (5, "kosakata", "'selami' khas AI"),
    "lanskap": (3, "kosakata", "'lanskap' khas AI"),
    "memberdayakan": (3, "kosakata", "'memberdayakan' khas AI"),
    "holistik": (4, "kosakata", "'holistik' khas AI"),
    "sinergi": (5, "kosakata", "'sinergi' klise korporat AI"),
    "mulus": (3, "kosakata", "'mulus' khas AI"),
    "tangguh": (2, "kosakata", "'tangguh' khas AI"),
    "krusial": (3, "kosakata", "'krusial' khas AI"),
    "memainkan peran penting": (5, "klise", "frase klise AI"),
    "berperan penting": (3, "klise", "frase klise AI"),
    "tak terhindarkan": (3, "klise", "frase klise AI"),
    "paradigma": (4, "kosakata", "'paradigma' khas AI"),
    "transformasi": (2, "kosakata", "'transformasi' khas AI"),
    "optimalisasi": (3, "kosakata", "'optimalisasi' khas AI"),
    "ekosistem": (2, "kosakata", "'ekosistem' khas AI"),
    "pilar utama": (4, "klise", "frase klise AI"),
    "landasan yang kuat": (4, "klise", "frase klise AI"),
    "menjadi kunci": (3, "klise", "frase klise AI"),
    "pada dasarnya": (2, "klise", "frasa pengisi"),
    "merupakan bukti": (4, "klise", "frase klise AI"),
    "menjadi bukti": (4, "klise", "frase klise AI"),
    "tidak hanya": (2, "struktur", "pola 'tidak hanya... tetapi juga' khas AI"),
    "tetapi juga": (2, "struktur", "pola 'tidak hanya... tetapi juga' khas AI"),
    "selain itu": (3, "transisi", "transisi formal berlebihan"),
    "lebih lanjut": (3, "transisi", "transisi formal berlebihan"),
    "dengan demikian": (4, "transisi", "transisi formal berlebihan"),
    "oleh karena itu": (3, "transisi", "transisi formal berlebihan"),
    "sebagai kesimpulan": (4, "klise", "penutup khas AI"),
    "kesimpulannya": (4, "klise", "penutup khas AI"),
    "ringkasnya": (3, "klise", "penutup khas AI"),
    "pada akhirnya": (3, "transisi", "transisi formal berlebihan"),
}

# Kata yang sering dibuka oleh teks mesin.
TRANSITION_OPENERS = [
    "furthermore", "moreover", "additionally", "in addition", "however",
    "therefore", "thus", "consequently", "overall", "ultimately", "notably",
    "importantly", "in conclusion", "in summary", "firstly", "secondly",
    "thirdly", "finally", "indeed", "meanwhile", "nevertheless", "nonetheless",
    "similarly", "likewise", "conversely",
    # Bahasa Indonesia
    "selain itu", "lebih lanjut", "dengan demikian", "oleh karena itu",
    "sebagai kesimpulan", "ringkasnya", "pada akhirnya", "pertama", "kedua",
    "ketiga", "akhirnya", "sementara itu", "meskipun demikian", "sebaliknya",
    "demikian pula", "terlebih lagi", "di samping itu",
]

TRANSITION_WORDS = TRANSITION_OPENERS + [
    "but", "and", "so", "also", "then", "hence", "still", "yet",
]

CONTRACTION_RE = (
    r"\b(?:can't|won't|don't|doesn't|didn't|isn't|aren't|wasn't|weren't|"
    r"hasn't|haven't|hadn't|wouldn't|shouldn't|couldn't|it's|that's|there's|"
    r"here's|let's|i'm|you're|we're|they're|i've|we've|they've|you've|i'll|"
    r"you'll|we'll|they'll|i'd|you'd|we'd|they'd)\b"
)

# Penanda permukaan untuk tebakan atribusi model tanpa LLM.
# Nama model -> daftar frasa penanda (lowercase).
MODEL_MARKERS: dict[str, list[str]] = {
    "GPT (OpenAI)": [
        "delve", "it's worth noting", "furthermore", "moreover", "in conclusion",
        "certainly", "here's", "overall", "robust", "seamless", "tapestry",
        "landscape", "underscore", "pivotal",
    ],
    "Claude (Anthropic)": [
        "that said", "nuanced", "caveat", "not just", "genuinely", "indeed",
        "it's worth noting", "however", "precisely", "in practice",
        "worth considering", "on the other hand",
    ],
    "Gemini (Google)": [
        "let's", "here's a", "key takeaways", "in summary", "breakdown",
        "let's break", "here's how", "**",
    ],
    "Llama (Meta)": [
        "in the ever-evolving landscape", "unlock", "harness", "delve",
        "elevate", "vibrant", "bustling", "game-changer", "you can",
    ],
    "DeepSeek": [
        "firstly", "secondly", "thirdly", "in summary", "moreover",
        "furthermore", "thus", "therefore", "in conclusion",
    ],
    "Mistral": [
        "indeed", "thus", "hence", "notably", "in essence", "arguably",
    ],
    "Qwen": [
        "firstly", "furthermore", "in conclusion", "overall", "therefore",
        "it is important to note",
    ],
    "Grok (xAI)": [
        "here's the deal", "honestly", "look,", "bottom line", "wild",
        "isn't", "you know",
    ],
}

MODEL_LABELS_ID = {
    "Human": "Manusia",
    "Uncertain": "Tidak dapat disimpulkan",
}
