"""TAYERS analiz motoru.

Katmanlar (Clean Architecture; bağımlılık yalnızca içeri doğru akar):

* ``domain``         – İş kuralları. Saf Python; G/Ç ve dış kütüphane yok.
* ``application``    – Kullanım senaryoları ve portlar (arayüzler).
* ``infrastructure`` – Portların gerçek uygulamaları: veritabanı, dosya, ayar.
* ``entrypoints``    – Komut satırı; nesneleri birbirine bağlayan tek yer.

Kurallar ``pyproject.toml`` içindeki import-linter sözleşmeleriyle denetlenir.
"""

__version__ = "0.1.0"
