from backend.chat.routes import is_greeting


def test_greetings_are_recognized_without_matching_company_questions():
    assert is_greeting("hi")
    assert is_greeting("  Good morning! ")
    assert is_greeting("hello there.")
    assert not is_greeting("Hi, what is our vacation policy?")
    assert not is_greeting("How do I upload a document?")
