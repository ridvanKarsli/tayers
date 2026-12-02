"""``config.yaml`` dosyasını okuyup doğrulanmış :class:`AnalysisConfig` üretir."""

from pathlib import Path

import yaml
from pydantic import ValidationError

from tayers_analysis.shared.application.config import AnalysisConfig
from tayers_analysis.shared.application.errors import ConfigurationError


def load_analysis_config(path: Path) -> AnalysisConfig:
    """Ayar dosyasını okur ve doğrular.

    Args:
        path: YAML dosyasının yolu.

    Raises:
        ConfigurationError: Dosya yoksa, YAML bozuksa ya da kurallara uymuyorsa.
            Mesaj, hatalı alanların tam yolunu içerir (ör. ``risk_score.weights``).
    """
    raw = _read_yaml(path)
    try:
        return AnalysisConfig.model_validate(raw)
    except ValidationError as error:
        raise ConfigurationError(_describe(path, error)) from error


def _read_yaml(path: Path) -> object:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ConfigurationError(f"Ayar dosyası bulunamadı: {path}") from error
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ConfigurationError(f"Ayar dosyası geçerli YAML değil: {path}\n{error}") from error


def _describe(path: Path, error: ValidationError) -> str:
    lines = [f"Ayar dosyası kurallara uymuyor: {path}"]
    for issue in error.errors():
        location = ".".join(str(part) for part in issue["loc"]) or "(kök)"
        lines.append(f"  - {location}: {issue['msg']}")
    return "\n".join(lines)
