from se_jobmarket_mcp.pipeline.seniority import required_years, seniority


def label(headline: str, text: str = "") -> str:
    return seniority(headline, text)[0]


def test_title_wins_over_the_text():
    assert label("Senior Java-utvecklare", "Minst 2 års erfarenhet") == "senior"
    assert label("Team Lead Backend", "minst 2 år") == "senior"  # guide: Lead in the title is senior
    assert label("Teknisk ledare IT") == "senior"
    assert label("Junior/Senior utvecklare") == "junior"  # the title accepts juniors
    assert label("Exjobb: maskininlärning", "5 års erfarenhet") == "student"
    assert label("Graduate Software Engineer") == "junior"


def test_years_give_mid_or_senior_and_the_highest_requirement_counts():
    assert label("Utvecklare", "Du har minst 2 års erfarenhet av Python") == "mid"  # experience is never junior
    assert label("Developer", "3-5 years of experience with Go") == "mid"  # a range by its minimum
    assert label("Developer", "at least 4 years of documented experience") == "senior"
    assert label("Developer", "at least five years in backend") == "senior"
    assert label("Developer", "5+ years as a developer, and 2+ years with Kafka") == "senior"
    assert label("Developer", "2+ years applied knowledge within software development") == "mid"
    assert label("Konsult", "Du har arbetat med Dynamics 365 i ca 3 år") == "mid"
    assert label("Utvecklare", "Bolaget grundades för 5 år sedan") == "unknown"  # not a requirement
    assert label("Konsult", "Vi har 15 års erfarenhet av bemanningsbranschen") == "unknown"  # the company's history
    assert required_years("2-5 års erfarenhet och 3+ years experience")[0] == 3


def test_junior_and_senior_about_the_role():
    assert label("Utvecklare", "Vi söker dig som är junior eller har minst 5 års erfarenhet") == "junior"
    assert label("Utvecklare", "Är du nyutexaminerad eller har jobbat några år?") == "junior"
    assert label("Koordinator", "Du är i början av din karriär") == "junior"
    assert label("Developer", "Early-career professionals welcome") == "junior"
    assert label("Developer", "We are looking for a Senior Javascript developer. 2+ years of React") == "senior"
    assert label("Developer", "mentoring junior staff; you have spent 3-5 years as a developer") == "mid"
    assert label("Konsult", "vi bemannar allt från juniora tjänster till chefer") == "unknown"
    assert label("Utvecklare", "Du har några års erfarenhet") == "mid"
    assert label("Developer", "several years of experience") == "mid"
    assert label("Developer", "extensive experience in C++") == "unknown"  # no number: no signal


def test_words_that_look_like_signals_but_are_not():
    assert label("Developer", "a graduate degree in computer science") == "unknown"
    assert label("Developer", "you will grow your seniority") == "unknown"
    assert label("Utvecklare", "du får seniora kollegor att lära av") == "unknown"  # colleagues, not the job


def test_student_in_the_text_only_without_other_signals():
    assert label("Utvecklare", "Vi erbjuder även exjobb") == "student"
    assert label("Utvecklare", "minst 5 års erfarenhet; vi erbjuder även exjobb") == "senior"
    assert label("Utvecklare", "Kanske studerar du fortfarande?") == "unknown"  # only accepting students


def test_a_plus_alone_makes_a_requirement_and_every_mention_is_seen():
    assert label("Developer", "5+ years in Java") == "senior"
    assert required_years("1 år C#, 2 år Java och 4 års erfarenhet av SQL")[0] == 4


def test_role_words_must_sit_right_next_to_junior_or_senior():
    assert label("Utvecklare", "såväl tjänstemannaavtalet som arbetaravtalet, från juniora tjänster") == "unknown"
    assert label("Utvecklare", "ett team med en bra mix av seniora och juniora utvecklare") == "unknown"


def test_article_director_word_ranges_and_more_phrasings():
    assert label("Konsult", "Vi söker nu för vår kunds räkning en senior systemkonsult") == "senior"
    assert label("R&D Director - Firmware platform") == "senior"
    assert label("Developer", "Two to five years' experience in software development") == "mid"
    assert label("Developer", "between 2 and 5 years of work experience") == "mid"
    assert label("Developer", "a minimum of 5 years working with software development") == "senior"
    assert label("Developer", "at least a couple of years of experience") == "mid"
    assert label("Utvecklare", "Vi söker både dig som kommer direkt från högskola/universitet") == "junior"
    assert label("Utvecklare", "you will work with senior developers") == "unknown"  # colleagues: plural, no article


def test_under_two_years_is_junior_unless_it_is_management_experience():
    assert label("Supporttekniker", "minst 1 års erfarenhet av att arbeta med support") == "junior"
    assert label("Webbutvecklare", "1-2 års erfarenhet av webbutveckling") == "junior"  # a range by its minimum
    assert label("Testledare", "Minst 1 år arbetslivserfarenhet av testledning eller kravledning") == "mid"
    assert label("Utvecklare", "Har du något års erfarenhet inom mjukvaruutveckling") == "junior"
    assert label("IT-tekniker", "Något eller några års erfarenhet av arbete i helpdesk") == "junior"
    assert label("Developer", "Have senior experience within Embedded systems and C++") == "senior"
    assert label("Utvecklare", "1 år C#, och minst 5 års erfarenhet av Java") == "senior"  # the highest counts


def test_more_phrasings_of_years_and_the_english_title_word():
    assert label("Developer", "5 or more years of experience") == "senior"
    assert label("Developer", "More than 5 years of experince") == "senior"  # the typo is common
    assert label("Developer", "A range from 3 up to 20+ years of experience") == "mid"  # a range by its minimum
    assert label("Product Manager", "Min years of experience: 5") == "senior"
    assert label("Systemförvaltare", "flerårig arbetslivserfarenhet av systemförvaltning") == "mid"
    assert label("Experienced Java Developer") == "senior"
    assert label("Developer", "We are looking for an experienced Java developer") == "unknown"  # text: no signal
    assert label("Erfaren systemutvecklare") == "senior"
    assert label("Erfarna utvecklare sökes") == "senior"
    assert label("Mjukvaruutvecklare med erfarenhet av C++") == "unknown"  # the noun "experience" is no signal
