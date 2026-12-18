"""Sentence boundaries shared by evidence extraction and negation annotation."""
import re


def split_sentences(text):
    """Keep punctuation and trailing text; preserve decimal points in lab values."""
    # Chinese full stops, question marks, and semicolons also delimit sentences
    # without whitespace. An English period must not split a decimal value.
    boundary = r"(?<=[。！？!?；;])|(?<=\.)(?=\s|$)|\n+"
    return [part.strip() for part in re.split(boundary, text) if part.strip()]


def mark_negated_sentences(text, contains_negation, marker, keywords, ignore_case=False):
    """Mark sentences containing both a negation cue and a restriction keyword."""
    keys = [str(key) for key in keywords if key and str(key).strip()]
    if ignore_case:
        keys = [key.casefold() for key in keys]

    def matches_keyword(sentence):
        value = sentence.casefold() if ignore_case else sentence
        return any(key in value for key in keys)

    return " ".join(
        sentence if sentence.startswith(marker) or not matches_keyword(sentence)
        or not contains_negation(sentence)
        else f"{marker} {sentence}"
        for sentence in split_sentences(text)
    )
