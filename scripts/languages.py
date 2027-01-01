"""The names of the package ctw.languages that the tests use. Task: remove this file."""

from ctw.languages import *  # noqa: F401, F403
from ctw.languages.german import (  # noqa: F401
    german_address,
    german_adjective_forms,
    german_noun_forms,
    german_verb_forms,
    mask_periods,
    normalize_german,
)
from ctw.languages.shared import normalize_numbers, outside_code  # noqa: F401
from ctw.languages.spanish import adjective_forms, normalize_prose_numbers, noun_forms, verb_address, verb_forms  # noqa: F401

NORMALIZE_PROSE = {language.code: language.facts.normalize_prose for language in ALL if language.facts.normalize_prose}  # noqa: F405
