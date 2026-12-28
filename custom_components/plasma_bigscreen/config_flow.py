"""Confirm the single local endpoint before registration."""

from subprocess import SubprocessError, TimeoutExpired

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback

from . import DOMAIN
from .client import ConnectionIssue, read


class BigscreenFlow(ConfigFlow, domain=DOMAIN):
    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        return BigscreenOptions()

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors = {}
        if user_input is not None:
            try:
                await self.hass.async_add_executor_job(read)
            except ConnectionIssue as err:
                errors["base"] = err.key
            except FileNotFoundError:
                errors["base"] = "missing_client"
            except TimeoutExpired:
                errors["base"] = "timeout"
            except PermissionError:
                errors["base"] = "proxy_permissions"
            except (OSError, SubprocessError):
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title="Plasma Bigscreen", data={})
        return self.async_show_form(step_id="user", errors=errors)


class BigscreenOptions(OptionsFlowWithReload):
    """Do not request application IDs unless the user opts in."""

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "track_focus", default=options.get("track_focus", False)
                    ): bool,
                    vol.Required(
                        "allow_source", default=options.get("allow_source", False)
                    ): bool,
                    vol.Required(
                        "allow_volume", default=options.get("allow_volume", False)
                    ): bool,
                }
            ),
        )
