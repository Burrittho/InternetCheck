import asyncio
import asyncssh
import logging
from typing import Optional
from pathlib import Path
from config.settings import settings

logger = logging.getLogger(__name__)

class SSHManager:
    """Gestor de conexiones SSH para ejecutar comandos remotos"""
    
    @staticmethod
    def _get_known_hosts_file():
        """
        Obtiene la ruta del archivo known_hosts para el proyecto.
        Si no existe, lo crea con configuración para aceptar automáticamente.
        """
        project_root = Path(__file__).parent.parent
        ssh_dir = project_root / ".ssh"
        ssh_dir.mkdir(exist_ok=True)
        known_hosts_file = ssh_dir / "known_hosts"
        
        # Crear archivo vacío si no existe
        if not known_hosts_file.exists():
            known_hosts_file.touch()
            logger.info(f"Creado archivo known_hosts: {known_hosts_file}")
            
        return str(known_hosts_file)
    
    @staticmethod
    async def _agregar_host_key(host: str, known_hosts_file: str):
        """
        Agrega automáticamente la clave del host al archivo known_hosts
        """
        try:
            # Primera conexión para obtener la clave del host
            async with asyncssh.connect(
                host,
                username=settings.SSH_USER,
                password=settings.SSH_PASSWORD,
                known_hosts=None,  # Aceptar sin verificar para obtener la clave
                connect_timeout=10
            ) as conn:
                # Obtener la clave del host
                host_key = conn.get_server_host_key()
                
                # Convertir la clave al formato OpenSSH
                key_data = host_key.export_public_key('openssh').decode('ascii').strip()
                
                # Agregar al archivo known_hosts
                with open(known_hosts_file, 'a', encoding='utf-8') as f:
                    f.write(f"{host} {key_data}\n")
                
                logger.info(f"Agregada clave del host {host} al archivo known_hosts")
                return True
        except asyncssh.PermissionDenied:
            logger.error(f"Error agregando clave del host {host}: Acceso denegado - verificar credenciales SSH")
            return False
        except asyncssh.ConnectionLost:
            logger.error(f"Error agregando clave del host {host}: Conexión perdida - dispositivo no responde")
            return False
        except asyncssh.TimeoutError:
            logger.error(f"Error agregando clave del host {host}: Timeout - dispositivo no responde a tiempo")
            return False
        except Exception as e:
            logger.error(f"Error agregando clave del host {host}: {e}")
            return False
    
    @staticmethod
    async def ejecutar_comando(host: str, comando: str) -> Optional[str]:
        """
        Ejecuta un comando SSH en el host especificado con verificación de known_hosts
        
        Args:
            host: Dirección IP o hostname del dispositivo
            comando: Comando a ejecutar remotamente
            
        Returns:
            str: Salida del comando o None si hay error grave de conexión
        """
        known_hosts_file = SSHManager._get_known_hosts_file()
        
        try:
            async with asyncssh.connect(
                host, 
                username=settings.SSH_USER, 
                password=settings.SSH_PASSWORD, 
                known_hosts=known_hosts_file,
                server_host_key_algs=['ssh-rsa', 'rsa-sha2-256', 'rsa-sha2-512', 'ssh-ed25519'],
                client_keys=None,
                connect_timeout=30,
                login_timeout=30,
            ) as cliente:
                resultado = await cliente.run(comando)
                salida = resultado.stderr + resultado.stdout
                logger.debug(f"Comando ejecutado en {host}: {comando[:50]}... | exit_status={resultado.exit_status}")
                logger.debug(f"Salida recibida: {repr(salida)}")
                return salida
                
        except asyncssh.HostKeyNotVerifiable:
            # Si la clave del host no está verificada, agregarla automáticamente
            logger.warning(f"Host {host} no está en known_hosts. Agregando automáticamente...")
            if await SSHManager._agregar_host_key(host, known_hosts_file):
                # Reintentar la conexión con la clave agregada
                try:
                    async with asyncssh.connect(
                        host, 
                        username=settings.SSH_USER, 
                        password=settings.SSH_PASSWORD, 
                        known_hosts=known_hosts_file,
                        server_host_key_algs=['ssh-rsa', 'rsa-sha2-256', 'rsa-sha2-512', 'ssh-ed25519'],
                        client_keys=None,
                        connect_timeout=30,
                        login_timeout=30,
                    ) as cliente:
                        resultado = await cliente.run(comando)
                        salida = resultado.stderr + resultado.stdout
                        logger.debug(f"Comando ejecutado en {host} (reintento): {comando[:50]}...")
                        return salida
                except Exception as e:
                    logger.error(f"Error en reintento para {host}: {e}")
                    return None
            else:
                logger.warning(f"No se pudo agregar la clave del host {host}. Saltando...")
                return None
        except asyncssh.PermissionDenied:
            logger.error(f"Error SSH en {host}: Acceso denegado - verificar credenciales")
            return None
        except asyncssh.ConnectionLost:
            logger.error(f"Error SSH en {host}: Conexión perdida - dispositivo no responde")
            return None
        except asyncssh.TimeoutError:
            logger.error(f"Error SSH en {host}: Timeout - dispositivo no responde a tiempo")
            return None
        except asyncssh.Error as e:
            logger.error(f"Error SSH en {host}: {e}")
            return None
        except Exception as e:
            logger.error(f"Error inesperado ejecutando comando SSH en {host}: {e}")
            return None
    
    @staticmethod
    async def verificar_conectividad(host: str) -> bool:
        """
        Verifica si es posible conectarse al host via SSH
        
        Args:
            host: Dirección IP o hostname del dispositivo
            
        Returns:
            bool: True si la conexión es exitosa, False en caso contrario
        """
        known_hosts_file = SSHManager._get_known_hosts_file()
        
        try:
            async with asyncssh.connect(
                host,
                username=settings.SSH_USER,
                password=settings.SSH_PASSWORD,
                known_hosts=known_hosts_file,
                server_host_key_algs=['ssh-rsa', 'rsa-sha2-256', 'rsa-sha2-512', 'ssh-ed25519'],
                client_keys=None,
                connect_timeout=10
            ) as cliente:
                # Ejecutar comando simple para verificar conectividad
                await cliente.run("echo 'test'")
                return True
        except asyncssh.HostKeyNotVerifiable:
            # Si la clave no está verificada, agregarla y reintentar
            if await SSHManager._agregar_host_key(host, known_hosts_file):
                try:
                    async with asyncssh.connect(
                        host,
                        username=settings.SSH_USER,
                        password=settings.SSH_PASSWORD,
                        known_hosts=known_hosts_file,
                        server_host_key_algs=['ssh-rsa', 'rsa-sha2-256', 'rsa-sha2-512', 'ssh-ed25519'],
                        client_keys=None,
                        connect_timeout=10
                    ) as cliente:
                        await cliente.run("echo 'test'")
                        return True
                except Exception:
                    return False
            return False
        except Exception as e:
            logger.warning(f"No se puede conectar a {host}: {e}")
            return False
