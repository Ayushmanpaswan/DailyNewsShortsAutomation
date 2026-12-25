"""A compact, source-attributed script for the 20-second news format."""
import re
from explainer.phase1 import make_script, split_sentences, PROFILES, clean

TARGET_SECONDS = 20

def select_short_hook(headline):
    """Build a crisp, scroll-stopping Hindi curiosity hook grounded in the headline."""
    topic = headline.casefold()
    prefix = re.split(r"[:：|–—]", headline, maxsplit=1)[0].strip()
    if prefix != headline and 1 <= len(prefix.split()) <= 5 and len(prefix) <= 45:
        return f"{prefix} पर बड़ा अपडेट क्या है?"
    if re.search(r"एक्सप्रेसवे|हाईवे|मेट्रो|रेलवे|बुलेट ट्रेन", topic):
        return "नए रूट और सफर में क्या बड़ा बदलाव हुआ?"
    if re.search(r"परीक्षा|भर्ती|छात्र|शिक्षा", topic):
        return "भर्ती और छात्रों के लिए बड़ा फैसला क्या है?"
    if re.search(r"इसरो|अंतरिक्ष|विज्ञान|चंद्रयान|तकनीक|एआई", topic):
        return "इस नए कदम से क्या बदलने वाला है?"
    if re.search(r"सुप्रीम कोर्ट|अदालत|सरकार|आरबीआई|बजट|नीति", topic):
        return "इस बड़े फैसले का सीधा असर किस पर होगा?"
    return "इस बड़ी खबर की सबसे अहम बात क्या है?"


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
    hook = select_short_hook(headline)
    ending = f"स्रोत {publisher}, आपकी क्या राय है?"
    reveal = headline
    fixed_words = len((hook + " " + reveal + " " + ending).split())
    budget = 48 - fixed_words
    preferred_budget = 40 - fixed_words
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
    # Prefer a concise fact around ~40 total words so TTS stays near natural 1.0x tempo.
    preferred = [s for s in sentences if len(s.split()) <= preferred_budget]
    explanation = max(preferred or sentences, key=lambda sentence: len(sentence.split()))
    sections = [{"role": role, "text": text, "voice_profile": dict(PROFILES[role])}
                for role, text in zip(("hook","reveal","explanation","ending"),
                                     (hook,reveal,explanation,ending))]
    base.update(sections=sections, script=" ".join(s["text"] for s in sections),
                target_seconds=[TARGET_SECONDS,TARGET_SECONDS],
                estimated_words=sum(len(s["text"].split()) for s in sections))
    return base
