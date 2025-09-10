import re
import pandas as pd
import logging
from typing import Tuple, Optional
from io import StringIO
from config.settings import settings

logger = logging.getLogger(__name__)

class DataAnalyzer:
    """Analizador de datos de conectividad y trazado de rutas"""
    
    @staticmethod
    def extraer_informacion_tabla(salida: str) -> pd.DataFrame:
        """
        Extrae información de la tabla 'show internet-connections table'
        
        Args:
            salida: Salida del comando SSH
            
        Returns:
            DataFrame con la información procesada
        """
        if not salida:
            logger.warning("No hay salida para procesar")
            return pd.DataFrame()

        # Filtrar líneas vacías y limpiar la salida
        salida_limpia = "\n".join(linea for linea in salida.splitlines() if linea)
        salida_limpia = re.sub(r'\s+bridge-name\s+', ' ', salida_limpia)

        # Identificar encabezados y datos
        lineas = salida_limpia.splitlines()
        if len(lineas) < 2:
            logger.warning("Salida insuficiente para crear DataFrame")
            return pd.DataFrame()
            
        encabezados = lineas[0].split()  # Primera línea como encabezado
        datos = lineas[1:]  # Resto como datos

        # Crear DataFrame manualmente
        try:
            df = pd.DataFrame([linea.split(maxsplit=len(encabezados)-1) for linea in datos], columns=encabezados)
            logger.debug(f"DataFrame creado con {len(df)} filas")
        except Exception as e:
            logger.error(f"Error creando DataFrame: {e}")
            return pd.DataFrame()

        # Filtrar solo las columnas relevantes
        columnas_presentes = [col for col in settings.COLUMNAS_REQUERIDAS if col in df.columns]

        if not columnas_presentes:
            logger.warning("No se encontraron las columnas requeridas en el DataFrame")
            return pd.DataFrame()

        # Filtrar por las interfaces válidas
        df = df[df['interface'].isin(settings.INTERFACES_VALIDAS)]

        # Seleccionar solo las columnas requeridas
        df_resultado = df[columnas_presentes]

        logger.debug(f"DataFrame filtrado: {len(df_resultado)} filas, columnas: {columnas_presentes}")
        return df_resultado
    
    @staticmethod
    def analizar_traceroute(salida_traceroute: str) -> Tuple[str, str]:
        """
        Analiza la salida del traceroute para determinar proveedor y estado
        
        Args:
            salida_traceroute: Salida del comando traceroute
            
        Returns:
            Tuple[str, str]: (proveedor, estado_trazado)
        """
        if not salida_traceroute:
            return "Fallo en conexión", "Fallo en conexión"

        # Paso 1: Buscar mensajes de error
        for linea in salida_traceroute.splitlines():
            if "No such device" in linea:
                return "Sin trazado", "Sin trazado"

        # Inicializar con valores por defecto
        proveedor = "Sin Conexion"
        trazado_estado = "Sin Conexion"

        # Paso 2: Detectar proveedor
        for linea in salida_traceroute.splitlines():
            match = re.search(r"(totalplay|telnor|konectate|uninet|Uninet)", linea, re.IGNORECASE)
            if match:
                if match.group(0).lower() == "uninet":
                    proveedor = "Telnor"
                else:
                    proveedor = match.group(0).capitalize()
                break

        # Paso 3: Evaluar estado del trazado
        for linea in salida_traceroute.splitlines():
            if "dns.google" in linea:
                trazado_estado = "Exitoso"
                break

        return proveedor, trazado_estado
    
    @staticmethod
    def analizar_nslookup(salida_nslookup: str) -> str:
        """
        Analiza la salida del comando nslookup para detectar proveedor
        
        Args:
            salida_nslookup: Salida del comando nslookup
            
        Returns:
            str: Nombre del proveedor detectado o "No se detectó"
        """
        if not salida_nslookup:
            return "No se detectó"

        # Dividir la salida en líneas y obtener las últimas tres
        lineas_nslookup = salida_nslookup.splitlines()
        ultimas_lineas = lineas_nslookup[-3:]
        texto_completo = " ".join(ultimas_lineas)
        
        match = re.search(r"(totalplay|telnor|konectate)", texto_completo, re.IGNORECASE)
        if match:
            return match.group(0).capitalize()
        
        return "No se detectó"
    
    @staticmethod
    def normalizar_interfaz(interfaz: str, tipo: str) -> str:
        """
        Normaliza el nombre de la interfaz según el tipo de conexión
        
        Args:
            interfaz: Nombre original de la interfaz
            tipo: Tipo de conexión
            
        Returns:
            str: Nombre normalizado de la interfaz
        """
        # Ajustar nombre de interfaz si es necesario
        if interfaz == "LAN5":
            return "WAN5"
        elif interfaz == "LAN6":
            return "WAN6"
        elif tipo == "pppoe":
            return "ppp0"
        else:
            return interfaz
