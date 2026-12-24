"""UI strings in the same language order as the settings selector."""


def tr(lang, en, ar, fr, de):
    return {"en": en, "ar": ar, "fr": fr, "de": de}.get(lang, en)
