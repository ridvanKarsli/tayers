"""Domain hataları.

Tüm TAYERS hataları :class:`TayersError` sınıfından türer; böylece giriş
noktaları (CLI) beklenen hataları tek yerde yakalayıp kullanıcıya anlaşılır
bir Türkçe mesaj gösterebilir, beklenmeyen hatalar ise yığın izini korur.
"""


class TayersError(Exception):
    """Kullanıcıya gösterilebilecek, beklenen tüm hataların ortak atası."""


class InvalidSchemaVersionError(TayersError):
    """Bir şema sürüm metni çözümlenemediğinde fırlatılır."""
