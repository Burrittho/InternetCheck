import asyncio
import logging
from typing import Tuple, Dict, List
import pandas as pd
from .license_analyzer import LicenseAnalyzer
from .ssh_manager import SSHManager
from .data_analyzer import DataAnalyzer
from .database_manager import DatabaseManager

logger = logging.getLogger(__name__)

class ConnectivityMonitor:
    """Monitor principal de conectividad de internet"""
    
    def __init__(self):
        self.ssh_manager = SSHManager()
        self.data_analyzer = DataAnalyzer()
        self.db_manager = DatabaseManager()
        self.license_analyzer = LicenseAnalyzer()
    
    async def detectar_proveedor(self, host: str, interfaz: str, tipo: str, ipv4: str) -> Tuple[str, str]:
        """
        Detecta el proveedor de internet mediante traceroute y análisis de la salida
        
        Args:
            host: IP del dispositivo a consultar
            interfaz: Interfaz de red a usar
            tipo: Tipo de conexión
            ipv4: Dirección IPv4 de la interfaz
            
        Returns:
            Tuple[str, str]: (proveedor, estado_trazado)
        """
        # Verificar si no hay conexión
        if ipv4 == "Sin conexion":
            return "Sin conexion", "Sin conexion"
        
        # Normalizar interfaz
        interfaz_normalizada = self.data_analyzer.normalizar_interfaz(interfaz, tipo)
        
        # Ejecutar traceroute
        comando = f"traceroute -i {interfaz_normalizada} 8.8.8.8"
        salida_traceroute = await self.ssh_manager.ejecutar_comando(host, comando)
        
        if not salida_traceroute:
            return "Fallo en conexión", "Fallo en conexión"
        
        # Analizar traceroute básico
        proveedor, trazado_estado = self.data_analyzer.analizar_traceroute(salida_traceroute)
        
        # Manejar casos especiales (!H y !N)
        proveedor, trazado_estado = await self._manejar_errores_especiales(
            salida_traceroute, host, ipv4, proveedor, trazado_estado
        )
        
        return proveedor, trazado_estado
    
    async def _manejar_errores_especiales(self, salida_traceroute: str, host: str, ipv4: str, 
                                        proveedor: str, trazado_estado: str) -> Tuple[str, str]:
        """
        Maneja errores especiales en el traceroute (!H y !N)
        
        Args:
            salida_traceroute: Salida del comando traceroute
            host: IP del dispositivo
            ipv4: Dirección IPv4
            proveedor: Proveedor detectado inicialmente
            trazado_estado: Estado inicial del trazado
            
        Returns:
            Tuple[str, str]: (proveedor_actualizado, estado_actualizado)
        """
        for linea in salida_traceroute.splitlines():
            if "!H" in linea or "!N" in linea:
                comando_nslookup = f"nslookup {ipv4}"
                salida_nslookup = await self.ssh_manager.ejecutar_comando(host, comando_nslookup)
                
                if salida_nslookup:
                    proveedor_nslookup = self.data_analyzer.analizar_nslookup(salida_nslookup)
                    if proveedor_nslookup != "No se detectó":
                        return proveedor_nslookup, "Exitoso"
                    else:
                        return "No se detectó", "Verificar"
                break
        
        return proveedor, trazado_estado
    
    async def procesar_host(self, host_data: Dict) -> bool:
        """
        Procesa un host individual para obtener información de conectividad
        
        Args:
            host_data: Diccionario con 'id' e 'ip' del host
            
        Returns:
            bool: True si el procesamiento fue exitoso
        """
        id_ip = host_data["id"]
        host = host_data["ip"]
        sucursal = host_data.get("name", "")

        logger.debug(f"Procesando host {host} (ID: {id_ip})")

        # --- Conectividad ---
        conectividad_ok = False
        salida_tabla = await self.ssh_manager.ejecutar_comando(host, "show internet-connections table")
        if not salida_tabla:
            logger.warning(f"Host {host} no generó salida válida para conectividad - continuando con licencia")
        else:
            df_filas = self.data_analyzer.extraer_informacion_tabla(salida_tabla)
            if df_filas.empty:
                logger.warning(f"No se pudo extraer información de conexiones para host {host}")
            else:
                resultados = []
                hay_conexion_valida = False
                
                for _, fila in df_filas.head(2).iterrows():
                    interfaz = fila.get("interface", "")
                    tipo = fila.get("type", "")
                    ipv4 = fila.get("ipv4-address", "Sin conexion")
                    if ipv4 is None:
                        ipv4 = "Sin conexion"
                    
                    # Si hay al menos una IP válida (no "Sin conexion"), marcamos que hay conexión
                    if ipv4 != "Sin conexion":
                        hay_conexion_valida = True
                    
                    proveedor, trazado_estado = await self.detectar_proveedor(host, interfaz, tipo, ipv4)
                    resultados.extend([proveedor, interfaz, tipo, ipv4, trazado_estado])
                
                # Solo guardamos si hay al menos una conexión válida
                if hay_conexion_valida:
                    conectividad_ok = self.db_manager.guardar_resultados_internet(id_ip, [id_ip] + resultados)
                    logger.debug(f"Host {host} - Conectividad actualizada en BD")
                else:
                    logger.info(f"Host {host} - Sin conexiones válidas, preservando datos anteriores")

        # --- Licencia ---
        licencia_ok = False
        try:
            licencia_ok = await self.license_analyzer.procesar_licencia_host({"id": id_ip, "name": sucursal, "ip": host})
        except Exception as e:
            logger.error(f"Error procesando licencia para host {host}: {e}")

        # Retorna True si al menos una consulta fue exitosa
        resultado_final = bool(conectividad_ok or licencia_ok)
        
        if not resultado_final:
            logger.warning(f"Host {host} falló completamente en conectividad y licencia")
        elif conectividad_ok and not licencia_ok:
            logger.info(f"Host {host} - Conectividad: OK, Licencia: FALLO")
        elif not conectividad_ok and licencia_ok:
            logger.info(f"Host {host} - Conectividad: FALLO, Licencia: OK")
        else:
            logger.debug(f"Host {host} procesado exitosamente")
            
        return resultado_final
    
    async def monitorear_todos_los_hosts(self) -> Dict[str, int]:
        """
        Monitorea todos los hosts obtenidos de la base de datos
        
        Returns:
            Dict con estadísticas del monitoreo
        """
        hosts = self.db_manager.obtener_hosts()
        if not hosts:
            logger.warning("No se encontraron hosts para monitorear")
            return {"total": 0, "procesados": 0, "fallidos": 0}
        
    # logger.info(f"Iniciando monitoreo de {len(hosts)} hosts")
        
        procesados = 0
        fallidos = 0
        
        async def procesar_y_contar(host):
            nonlocal procesados, fallidos
            exito = await self.procesar_host(host)
            if exito:
                procesados += 1
            else:
                fallidos += 1
        
        # Procesar todos los hosts de forma concurrente
        await asyncio.gather(*[procesar_y_contar(host) for host in hosts])
        
        estadisticas = {
            "total": len(hosts),
            "procesados": procesados,
            "fallidos": fallidos
        }
        
    # logger.info(f"Monitoreo completado: {estadisticas}")
        return estadisticas
