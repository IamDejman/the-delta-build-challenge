from delta.normalize import clean_name, norm_email, norm_location, norm_name, norm_url


def test_url_variants_share_one_key():
    variants = [
        "https://www.linkedin.com/in/carla-diaz",
        "https://www.linkedin.com/in/carla-diaz/",
        "http://linkedin.com/in/Carla-Diaz?trk=x",
        "  https://www.linkedin.com/in/carla-diaz#top ",
    ]
    assert {norm_url(v) for v in variants} == {"linkedin.com/in/carla-diaz"}


def test_url_blank():
    assert norm_url("") == ""
    assert norm_url(None) == ""


def test_clean_name_drops_emoji_and_credentials():
    assert clean_name("Carla", "Diaz 🌱") == "Carla Diaz"
    assert clean_name("Ben", "Okoro, MBA") == "Ben Okoro"
    assert clean_name("Dr. Ana", "Silva") == "Ana Silva"


def test_clean_name_fixes_shouted_words_only():
    assert clean_name("AMIR", "van der Berg") == "Amir van der Berg"
    assert clean_name("GÜLBANI", "Çorlu") == "Gülbani Çorlu"
    assert clean_name("Ed", "Vos, van") == "Ed Vos, van"


def test_norm_name_ignores_case_accents_and_credentials():
    assert norm_name("Gülbani Çorlu") == norm_name("GULBANI CORLU") == "gulbani corlu"
    assert norm_name("Chiara Benedetti, MBA") == "chiara benedetti"


def test_norm_email_lowercases_and_transliterates():
    assert norm_email(" Carla.Díaz@Example.com ") == "carla.diaz@example.com"
    assert norm_email("jürgen@müller.de") == "jurgen@muller.de"
    assert norm_email(None) == ""


def test_norm_location():
    assert norm_location("Berlin Metropolitan Area") == "berlin"
    assert norm_location("Berlin, Germany") == "berlin"
    assert norm_location("San Francisco Bay Area") == "san francisco"
    assert norm_location("Remote") == "remote"
    assert norm_location(None) == ""
