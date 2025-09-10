import pymysql
import logging
from typing import List, Dict, Optional
import pandas as pd
from config.settings import settings

logger = logging.getLogger(__name__)

class DatabaseManager:
    """Gestor de conexiones y operaciones de base de datos"""
    
    @staticmethod
    def obtener_conexion():
        """Obtiene una conexión a la base de datos"""
        return pymysql.connect(
            host=settings.DB_HOST,
            port=settings.DB_PORT,
            user=settings.DB_USER,
            password=settings.DB_PASSWORD,
            database=settings.DB_NAME,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
        )
    
    @staticmethod
    def obtener_hosts() -> List[Dict]:
        """Obtiene la lista de hosts desde la base de datos"""
        conexion = None
        try:
            conexion = DatabaseManager.obtener_conexion()
            with conexion.cursor() as cursor:
                cursor.execute("SELECT id, ip FROM ofbmonitor.ips")
                hosts = cursor.fetchall()
                logger.info(f"Se obtuvieron {len(hosts)} hosts de la base de datos")
                return hosts
        except Exception as e:
            logger.error(f"Error al obtener hosts: {e}")
            return []
        finally:
            if conexion:
                conexion.close()
    
    @staticmethod
    def guardar_resultados_internet(id_ip: int, resultados: List) -> bool:
        """
        Guarda los resultados del monitoreo de internet en la base de datos
        
        Args:
            id_ip: ID del host en la base de datos
            resultados: Lista con los datos a guardar [id_ip, proveedor1, interfaz1, ...]
            
        Returns:
            bool: True si se guardó exitosamente, False en caso contrario
        """
        try:
            # Validar y rellenar valores en resultados
            if len(resultados) < 11:  # 1 para id_ip, 10 para los demás campos
                logger.warning(f"Resultados incompletos detectados: {resultados}")
                resultados += ["Sin informacion"] * (11 - len(resultados))
            
            # Asegurarse de que no haya valores NaN
            resultados = ["Sin informacion" if pd.isna(val) or val == "" else val for val in resultados]
            
            with DatabaseManager.obtener_conexion() as conexion:
                with conexion.cursor() as cursor:
                    query = """
                    INSERT INTO ofbmonitor.check_internet
                        (ip_id, proveedor1, interfaz1, tipo1, ip1, trazado1, proveedor2, interfaz2, tipo2, ip2, trazado2, fecha)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON DUPLICATE KEY UPDATE
                        proveedor1 = VALUES(proveedor1),
                        interfaz1 = VALUES(interfaz1),
                        tipo1 = VALUES(tipo1),
                        ip1 = VALUES(ip1), 
                        trazado1 = VALUES(trazado1), 
                        proveedor2 = VALUES(proveedor2), 
                        interfaz2 = VALUES(interfaz2), 
                        tipo2 = VALUES(tipo2), 
                        ip2 = VALUES(ip2), 
                        trazado2 = VALUES(trazado2), 
                        fecha = NOW();
                    """
                    cursor.execute(query, resultados)
                    conexion.commit()
                    logger.debug(f"Resultados guardados exitosamente para IP ID: {id_ip}")
                    return True
        except Exception as e:
            logger.error(f"Error al guardar resultados para ID {id_ip}: {e}")
            return False
