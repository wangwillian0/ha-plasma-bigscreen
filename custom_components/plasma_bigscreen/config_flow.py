"""Confirm the single local endpoint before registration."""

from subprocess import SubprocessError

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from . import DOMAIN
from .reader import read


class BigscreenFlow(ConfigFlow, domain=DOMAIN):
    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors = {}
        if user_input is not None:
            try:
                await self.hass.async_add_executor_job(read)
            except (OSError, SubprocessError):
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title="Plasma Bigscreen", data={})
        return self.async_show_form(step_id="user", errors=errors)
