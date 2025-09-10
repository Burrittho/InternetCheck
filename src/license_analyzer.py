import re
import logging
from typing import Tuple, Optional
from src.ssh_manager import SSHManager
from src.database_manager import DatabaseManager

logger = logging.getLogger(__name__)

class LicenseAnalyzer:
    """Analizador de información de licencias para dispositivos"""
    def __init__(self):
        self.ssh_manager = SSHManager()
        self.db_manager = DatabaseManager()

    async def extraer_mac_lic(self, host: str) -> Tuple[str, str]:
        comando_lic = "cplic print"
        fecha_exp, mac = "Sin procesar", "Sin procesar"
        salida_lic = await self.ssh_manager.ejecutar_comando(host, comando_lic)
        if salida_lic:
            try:
                fecha_exp_match = re.search(r"([0-9]{2}[A-Za-z]{3}[0-9]{4})", salida_lic)
                if fecha_exp_match:
                    fecha_exp = fecha_exp_match.group(0).strip()
                    fecha_exp = f"{fecha_exp[0:2]}/{fecha_exp[2:5]}/{fecha_exp[5:]}"
                else:
                    fecha_exp = "No disponible"
                mac_match = re.search(r"(CK-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2})", salida_lic)
                if mac_match:
                    mac = mac_match.group(0)[3:]
                else:
                    mac = "No disponible"
            except Exception as e:
                logger.error(f"Error al procesar salida de licencia para {host}: {e}")
        else:
            logger.warning(f"Salida de comando de licencia nula para {host}")
        return fecha_exp, mac

    async def extraer_url(self, host: str) -> str:
        comando_url = "show reach-my-device"
        url = "Sin procesar"
        salida_url = await self.ssh_manager.ejecutar_comando(host, comando_url)
        logger.debug(f"Salida cruda de reach-my-device para {host}: {repr(salida_url)}")
        if salida_url:
            try:
                url_match = re.search(r"web:\s+(https?://[^\s]+)", salida_url)
                if url_match:
                    url = url_match.group(1).strip()
                else:
                    url = "No disponible"
            except Exception as e:
                logger.error(f"Error al procesar salida de URL para {host}: {e}")
        else:
            logger.warning(f"Salida de comando URL nula para {host}")
        return url

    def guardar_licencia(self, id_ip: int, fecha_exp: str, mac: str, url: str) -> bool:
        try:
            with self.db_manager.obtener_conexion() as conexion:
                with conexion.cursor() as cursor:
                    query = """
                    INSERT INTO ofbmonitor.licencia (ip_id, expiracion, mac, url, fecha)
                    VALUES (%s, %s, %s, %s, NOW())
                    ON DUPLICATE KEY UPDATE
                    expiracion = VALUES(expiracion),
                    mac = VALUES(mac),
                    url = VALUES(url),
                    fecha = NOW();
                    """
                    cursor.execute(query, (id_ip, fecha_exp, mac, url))
                    conexion.commit()
                    return True
        except Exception as e:
            logger.error(f"Error al guardar licencia para ID {id_ip}: {e}")
            return False

    async def procesar_licencia_host(self, host_data: dict) -> bool:
        id_ip, host = host_data["id"], host_data["ip"]
        fecha_exp, mac = await self.extraer_mac_lic(host)
        import asyncio
        await asyncio.sleep(0.5)  # Espera breve para evitar saturación de sesión SSH
        url = await self.extraer_url(host)
        return self.guardar_licencia(id_ip, fecha_exp, mac, url)
