"""Client série minimal pour le kit M1S_UPS."""
from __future__ import annotations

import asyncio
import logging
import re

import serial  # pyserial — pour l'exception, distincte de serial_asyncio_fast
import serial_asyncio_fast as serial_asyncio

from .const import (
    CMD_NOTIFY_POWEROFF,
    CMD_QUERY_CHARGER,
    CMD_QUERY_FIRMWARE,
    CMD_QUERY_PWRBTN_GPIO,
    CMD_QUERY_RESET_GPIO,
    CMD_QUERY_VOLTAGE,
    RE_CHARGER_RESPONSE,
    RE_FIRMWARE_RESPONSE,
    RE_POWEROFF_RESPONSE,
    RE_PWRBTN_GPIO_RESPONSE,
    RE_RESET_GPIO_RESPONSE,
    RE_VOLTAGE_RESPONSE,
)

_LOGGER = logging.getLogger(__name__)

RESPONSE_TIMEOUT = 2.0


class M1sUpsSerialError(Exception):
    """Erreur de communication avec le kit UPS."""


class M1sUpsClient:
    """Ouvre et maintient une connexion série vers le kit UPS."""

    def __init__(self, port: str, baudrate: int) -> None:
        self._port = port
        self._baudrate = baudrate
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()

    async def async_connect(self) -> None:
        """Ouvre le port série s'il ne l'est pas déjà."""
        if self._writer is not None:
            return
        try:
            self._reader, self._writer = await serial_asyncio.open_serial_connection(
                url=self._port, baudrate=self._baudrate
            )
        except (OSError, serial.SerialException) as err:
            raise M1sUpsSerialError(f"Impossible d'ouvrir {self._port}: {err}") from err

    async def async_close(self) -> None:
        """Ferme la connexion série."""
        if self._writer is not None:
            self._writer.close()
            self._reader = None
            self._writer = None

    async def _async_query(self, cmd: bytes, pattern: re.Pattern) -> re.Match:
        """Envoie une trame et retourne le match de la trame de réponse attendue."""
        async with self._lock:
            await self.async_connect()
            assert self._reader is not None
            assert self._writer is not None

            self._writer.write(cmd)
            await self._writer.drain()
            _LOGGER.debug("Trame envoyée: %s", cmd)

            deadline = asyncio.get_event_loop().time() + RESPONSE_TIMEOUT
            while True:
                remaining = deadline - asyncio.get_event_loop().time()
                if remaining <= 0:
                    await self.async_close()
                    raise M1sUpsSerialError("Pas de réponse du kit UPS (timeout)")
                try:
                    raw = await asyncio.wait_for(
                        self._reader.readuntil(b"#"), timeout=remaining
                    )
                except asyncio.TimeoutError as err:
                    await self.async_close()
                    raise M1sUpsSerialError(
                        "Pas de réponse du kit UPS (timeout)"
                    ) from err
                except asyncio.IncompleteReadError as err:
                    await self.async_close()
                    raise M1sUpsSerialError("Connexion série interrompue") from err

                match = pattern.search(raw)
                if match:
                    _LOGGER.debug("Trame reçue: %s", raw)
                    return match
                # Trame reçue mais ne correspondant pas à ce qu'on attend
                # (ex: trame résiduelle d'un rapport auto) -> on relit.
                _LOGGER.debug("Trame ignorée (ne correspond pas): %s", raw)

    async def async_read_voltage_mv(self) -> int:
        """Envoie la requête de tension et retourne la valeur en mV."""
        match = await self._async_query(CMD_QUERY_VOLTAGE, RE_VOLTAGE_RESPONSE)
        return int(match.group(1))

    async def async_read_charger_state(self) -> tuple[bool, bool]:
        """Retourne (full, chrg) tels que renvoyés par le kit UPS."""
        match = await self._async_query(CMD_QUERY_CHARGER, RE_CHARGER_RESPONSE)
        full = match.group(1) == b"1"
        chrg = match.group(2) == b"1"
        return full, chrg

    async def async_read_firmware_version(self) -> str:
        """Retourne la version firmware (ex: 'V0-6')."""
        match = await self._async_query(CMD_QUERY_FIRMWARE, RE_FIRMWARE_RESPONSE)
        return match.group(1).decode()

    async def async_notify_poweroff(self) -> None:
        """Notifie le kit UPS qu'un arrêt logiciel a été déclenché.

        À appeler avant d'arrêter HAOS pour que le kit passe en sommeil
        proprement et redémarre automatiquement au retour du secteur,
        plutôt que de subir la coupure matérielle forcée.
        """
        await self._async_query(CMD_NOTIFY_POWEROFF, RE_POWEROFF_RESPONSE)

    async def async_read_reset_gpio(self) -> bool:
        """Lit l'état (High=True/Low=False) de la broche RESET, sans la modifier.

        Utilise la donnée '*' (lecture seule d'après le protocole documenté).
        Ne JAMAIS envoyer '0' ou '1' ici : ça pilote réellement la broche.
        """
        match = await self._async_query(CMD_QUERY_RESET_GPIO, RE_RESET_GPIO_RESPONSE)
        return match.group(1) == b"1"

    async def async_read_pwrbtn_gpio(self) -> bool:
        """Lit l'état (High=True/Low=False) de la broche PWRBTN, sans la modifier.

        Utilise la donnée '*' (lecture seule d'après le protocole documenté).
        Ne JAMAIS envoyer '0' ou '1' ici : ça pilote réellement la broche.
        """
        match = await self._async_query(CMD_QUERY_PWRBTN_GPIO, RE_PWRBTN_GPIO_RESPONSE)
        return match.group(1) == b"1"
