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
            logger.warning(f"Sin conexión SSH para obtener licencia de {host}")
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
            logger.warning(f"Sin conexión SSH para obtener URL de {host}")
        return url

    async def extraer_diagnostico(self, host: str) -> Tuple[str, str, str, str]:
        """
        Extrae información del comando 'show diag'
        Returns: (current_image, previous_image, default_image, serial_number)
        """
        comando_diag = "show diag"
        current_image = "No disponible"
        previous_image = "No disponible"
        default_image = "No disponible"
        serial_number = "No disponible"
        
        salida_diag = await self.ssh_manager.ejecutar_comando(host, comando_diag)
        if salida_diag:
            try:
                # Buscar Current image name
                current_match = re.search(r"Current image name:\s*([^\n\r]+)", salida_diag)
                if current_match:
                    current_image = current_match.group(1).strip()
                
                # Buscar Previous image name
                previous_match = re.search(r"Previous image name:\s*([^\n\r]+)", salida_diag)
                if previous_match:
                    prev_value = previous_match.group(1).strip()
                    if prev_value != "<Undefined>":
                        previous_image = prev_value
                
                # Buscar Default image name
                default_match = re.search(r"Default image name:\s*([^\n\r]+)", salida_diag)
                if default_match:
                    default_image = default_match.group(1).strip()
                
                # Buscar Serial number
                serial_match = re.search(r"Serial number:\s*([^\n\r]+)", salida_diag)
                if serial_match:
                    serial_number = serial_match.group(1).strip()
                    
            except Exception as e:
                logger.error(f"Error al procesar salida de diagnóstico para {host}: {e}")
        else:
            logger.warning(f"Sin conexión SSH para obtener diagnóstico de {host}")
        
        return current_image, previous_image, default_image, serial_number

    async def extraer_version(self, host: str) -> Tuple[str, str]:
        """
        Extrae información del comando 'ver'
        Returns: (modelo, version)
        """
        comando_ver = "ver"
        modelo = "No disponible"
        version = "No disponible"
        
        salida_ver = await self.ssh_manager.ejecutar_comando(host, comando_ver)
        if salida_ver:
            try:
                # Buscar el patrón completo: This is Check Point's 1535 Appliance R81.10.10 - Build 945
                ver_match = re.search(r"This is (Check Point's [0-9]+) Appliance ([R][0-9]+\.[0-9]+\.[0-9]+)", salida_ver)
                if ver_match:
                    modelo = ver_match.group(1).strip()
                    version = ver_match.group(2).strip()
                    
            except Exception as e:
                logger.error(f"Error al procesar salida de versión para {host}: {e}")
        else:
            logger.warning(f"Sin conexión SSH para obtener versión de {host}")
        
        return modelo, version

    def guardar_licencia(self, id_ip: int, fecha_exp: str, mac: str, url: str, 
                        firmware: str, firmware_last: str, firmware_default: str, 
                        serie: str, modelo: str, version: str) -> bool:
        try:
            with self.db_manager.obtener_conexion() as conexion:
                with conexion.cursor() as cursor:
                    query = """
                    INSERT INTO ofbmonitor.licencia (ip_id, expiracion, mac, url, firmware, 
                                                   firmware_last, firmware_default, serie, 
                                                   modelo, version, fecha)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                    ON DUPLICATE KEY UPDATE
                    expiracion = VALUES(expiracion),
                    mac = VALUES(mac),
                    url = VALUES(url),
                    firmware = VALUES(firmware),
                    firmware_last = VALUES(firmware_last),
                    firmware_default = VALUES(firmware_default),
                    serie = VALUES(serie),
                    modelo = VALUES(modelo),
                    version = VALUES(version),
                    fecha = NOW();
                    """
                    cursor.execute(query, (id_ip, fecha_exp, mac, url, firmware, 
                                         firmware_last, firmware_default, serie, 
                                         modelo, version))
                    conexion.commit()
                    return True
        except Exception as e:
            logger.error(f"Error al guardar licencia para ID {id_ip}: {e}")
            return False

    async def procesar_licencia_host(self, host_data: dict) -> bool:
        id_ip, host = host_data["id"], host_data["ip"]
        
        # Extraer información de licencia
        fecha_exp, mac = await self.extraer_mac_lic(host)
        
        import asyncio
        await asyncio.sleep(0.5)  # Espera breve para evitar saturación de sesión SSH
        
        # Extraer URL
        url = await self.extraer_url(host)
        
        await asyncio.sleep(0.5)  # Espera breve entre comandos
        
        # Extraer información de diagnóstico
        firmware, firmware_last, firmware_default, serie = await self.extraer_diagnostico(host)
        
        await asyncio.sleep(0.5)  # Espera breve entre comandos
        
        # Extraer información de versión
        modelo, version = await self.extraer_version(host)
        
        # Verificar si obtuvimos información válida
        datos_validos = [fecha_exp, mac, url, firmware, serie, modelo, version]
        hay_datos_validos = any(dato not in ["Sin procesar", "No disponible"] for dato in datos_validos)
        
        # Solo guardar si tenemos información válida
        if hay_datos_validos:
            resultado = self.guardar_licencia(id_ip, fecha_exp, mac, url, firmware, 
                                            firmware_last, firmware_default, serie, 
                                            modelo, version)
            if resultado:
                logger.debug(f"Host {host} - Información de licencia actualizada en BD")
            return resultado
        else:
            logger.info(f"Host {host} - Sin información válida de licencia, preservando datos anteriores")
            return False
