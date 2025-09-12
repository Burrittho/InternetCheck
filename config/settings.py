import os
from dotenv import load_dotenv
from pathlib import Path

# Cargar configuración desde archivo .env
config_path = Path(__file__).parent / "config.env"
load_dotenv(config_path)

class Settings:
    """Configuración centralizada para el proyecto InternetCheck"""
    
    # Configuración SSH
    SSH_USER = os.getenv("SSH_USER")  
    SSH_PASSWORD = os.getenv("SSH_PASSWORD") 
    
    # Configuración de Base de Datos
    DB_HOST = os.getenv("DB_HOST")
    DB_PORT = int(os.getenv("DB_PORT", 3306))
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_NAME = os.getenv("DB_DATABASE")
    DB_CONNECTION_LIMIT = int(os.getenv("DB_CONNECTION_LIMIT", 800))
    
    # Configuración del proyecto
    INTERFACES_VALIDAS = ["WAN", "DMZ", "LAN5", "LAN6"]
    COLUMNAS_REQUERIDAS = ['interface', 'type', 'ipv4-address']
    
    @classmethod
    def validate_config(cls):
        """Valida que todas las configuraciones requeridas estén presentes"""
        required_vars = [
            cls.SSH_USER, cls.SSH_PASSWORD, cls.DB_HOST, 
            cls.DB_USER, cls.DB_PASSWORD, cls.DB_NAME
        ]
        if not all(required_vars):
            raise ValueError("Faltan variables de configuración requeridas")
        return True

# Instancia global de configuración
settings = Settings()
