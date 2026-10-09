"""Small source fixture used by the browser integration test."""


def count_words(text):
    """Count whitespace separated words in a string."""
    return len(text.split())
