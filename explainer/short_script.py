"""A compact, source-attributed script for the 20-second news format."""
import re
from explainer.phase1 import make_script, split_sentences, PROFILES, clean

TARGET_SECONDS = 20

def make_20s_script(story):
    base = make_script(story)
    headline = base["story"]["headline"]
    # Drop only clearly separated promotional tails; never remove qualifiers
    # from factual statements or make a headline more certain.
    headline = re.split(r"[;；|]\s*(?:जानें|देखें|पढ़ें|समझें)(?=\s|$)", headline, maxsplit=1)[0].strip()
    headline = headline.rstrip("।.!?") + "।"
    if len(headline.split()) > 24:
        raise ValueError("Headline is too long for an accurate 20-second narration")
    publisher = {"Dainik Jagran": "दैनिक जागरण", "Live Hindustan": "लाइव हिंदुस्तान",
                 "NDTV Hindi": "एनडीटीवी हिंदी"}.get(base["story"]["publisher"], base["story"]["publisher"])
    if base["sensitive"]:
        raise ValueError("Sensitive news is not selected for automated short publication")
    topic = headline.casefold()
    hook = ("सफर में क्या बदलेगा?" if re.search(r"एक्सप्रेसवे|हाईवे|मेट्रो|रेलवे|बुलेट ट्रेन", topic)
            else "छात्रों के लिए अहम खबर।" if re.search(r"परीक्षा|भर्ती|छात्र|शिक्षा", topic)
            else "विज्ञान जगत से अपडेट।" if re.search(r"इसरो|अंतरिक्ष|विज्ञान|चंद्रयान", topic)
            else "क्या है नया अपडेट?")
    ending = "पूरी जानकारी स्रोत में देखें।"
    reveal = f"{publisher} के अनुसार, {headline}"
    budget = 48 - len((hook + " " + reveal + " " + ending).split())
    raw = split_sentences(clean(story["detail"]))
    sentences = []
    dependent = re.compile(r"^(जिससे|इससे|इसके अलावा|वहीं|हालांकि|उसने|उन्होंने|इसके बाद|लेकिन|परंतु)(?=\s|$|[,।.!?])")
    for i, sentence in enumerate(raw):
        sentence = re.sub(r"^[A-Za-z][A-Za-z0-9 ,/&-]{2,55}:\s*", "", sentence.strip())
        if dependent.match(sentence):
            continue
        if sentence.rstrip("।.!?") == headline.rstrip("।.!?"):
            continue
        if re.search(r"(बड़ी जानकारी सामने आई है|जानिए पूरी खबर|पूरी खबर पढ़ें)[।.!]?$", sentence):
            continue
        # Include immediately following explanatory/qualifying clauses as a unit.
        # If the complete unit doesn't fit, reject it rather than lose a caveat.
        pieces = [sentence]
        for following in raw[i+1:]:
            if not dependent.match(following.strip()):
                break
            pieces.append(following.strip())
        sentence = " ".join(pieces)
        n = len(sentence.split())
        if 5 <= n <= budget:
            sentences.append(sentence.rstrip("।.!?") + "।")
    if not sentences:
        raise ValueError("No complete non-repetitive source fact fits 20 seconds")
    # One additional complete sentence, not an invented explanation.
    explanation = max(sentences, key=lambda sentence: len(sentence.split()))
    sections = [{"role": role, "text": text, "voice_profile": dict(PROFILES[role])}
                for role, text in zip(("hook","reveal","explanation","ending"),
                                     (hook,reveal,explanation,ending))]
    base.update(sections=sections, script=" ".join(s["text"] for s in sections),
                target_seconds=[TARGET_SECONDS,TARGET_SECONDS],
                estimated_words=sum(len(s["text"].split()) for s in sections))
    return base
