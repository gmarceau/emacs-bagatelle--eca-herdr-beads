"""The settings of eca-herdr-goatbetween and hcs: default.yml beside this
module, with local.yml deep-merged over it (misty-config). Each entry point
loads them once, with `load`, and passes the values down."""
from misty_config import find_config_dir
from misty_config import load as load_config
from pydantic import BaseModel, ConfigDict, PositiveFloat, model_validator

# Seconds herdr-core holds a template's first message for the herdr tab's
# first report (hc 0.1.23; it cannot be changed).
HC_FIRST_MESSAGE_LIMIT = 60.0


class _Section(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class GoatbetweenSettings(_Section):
    """The goatbetween's timeouts, in seconds."""

    emacs_timeout: PositiveFloat
    hc_timeout: PositiveFloat
    attach_timeout: PositiveFloat
    layout_timeout: PositiveFloat

    @model_validator(mode="after")
    def _reports_before_hc_gives_up(self) -> "GoatbetweenSettings":
        """A new chat's herdr tab reports within two answers of Emacs (the
        create, then a poll) and one of hc (the label), or ends: that must
        fit in the time hc holds the template's first message."""
        if 2 * self.emacs_timeout + self.hc_timeout >= HC_FIRST_MESSAGE_LIMIT:
            raise ValueError(f"2 * emacs_timeout + hc_timeout must stay under "
                             f"{HC_FIRST_MESSAGE_LIMIT:g} s, hc's hold on a first message")
        return self


class HcsSettings(_Section):
    """hcs's timeouts, in seconds."""

    eca_timeout: PositiveFloat
    layout_timeout: PositiveFloat
    claim_timeout: PositiveFloat
    register_timeout: PositiveFloat


class Settings(_Section):
    """All the settings."""

    goatbetween: GoatbetweenSettings
    hcs: HcsSettings


def load() -> Settings:
    """The settings: default.yml with local.yml over it. Raises
    misty_config.ConfigError when they can't be read or are not valid."""
    return load_config(find_config_dir(__file__), Settings)
