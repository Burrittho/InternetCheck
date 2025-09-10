#!/usr/bin/env python3
"""
InternetCheck - Monitor de Conectividad de Internet para dispositivos Checkpoint
"""

import asyncio
import logging
logging.getLogger("asyncssh").setLevel(logging.WARNING)
import sys
from pathlib import Path
from rich.progress import Progress
from rich.console import Console

# Agregar el directorio raíz al path para imports
sys.path.append(str(Path(__file__).parent))

from config.settings import settings
from src.connectivity_monitor import ConnectivityMonitor

# Configuración del logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('internet_check.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class InternetCheckApp:
    """Aplicación principal del monitor de conectividad"""
    
    def __init__(self):
        self.console = Console()
        self.monitor = ConnectivityMonitor()
    
    def validar_configuracion(self) -> bool:
        """Valida la configuración antes de iniciar"""
        try:
            settings.validate_config()
            self.console.print("[green]✓[/green] Configuración validada correctamente")
            return True
        except ValueError as e:
            self.console.print(f"[red]✗[/red] Error en configuración: {e}")
            return False
    
    async def ejecutar_monitoreo(self):
        """Ejecuta el monitoreo principal con barra de progreso"""
        
        if not self.validar_configuracion():
            return False
        
        self.console.print("\n[bold blue]🌐 Monitor de Conectividad Internet - Checkpoint[/bold blue]")
        self.console.print("=" * 60)
        
        # Obtener hosts para mostrar progreso
        hosts = self.monitor.db_manager.obtener_hosts()
        if not hosts:
            self.console.print("[red]No se encontraron hosts para monitorear[/red]")
            return False
        
        self.console.print(f"[cyan]Hosts a monitorear:[/cyan] {len(hosts)}")
        
        # Ejecutar monitoreo con barra de progreso
        with Progress() as progress:
            task = progress.add_task("Monitoreando conectividad...", total=len(hosts))
            
            procesados = 0
            fallidos = 0
            
            async def procesar_con_progreso(host_data):
                nonlocal procesados, fallidos
                exito = await self.monitor.procesar_host(host_data)
                if exito:
                    procesados += 1
                else:
                    fallidos += 1
                progress.update(task, advance=1)
            
            # Ejecutar procesamiento concurrente
            await asyncio.gather(*[procesar_con_progreso(host) for host in hosts])
        
        # Mostrar resultados
        self.console.print("\n[bold green]📊 Resultados del Monitoreo[/bold green]")
        self.console.print("-" * 40)
        self.console.print(f"[green]✓ Hosts procesados exitosamente:[/green] {procesados}")
        self.console.print(f"[red]✗ Hosts con errores:[/red] {fallidos}")
        self.console.print(f"[blue]📈 Total procesados:[/blue] {len(hosts)}")
        
        if fallidos > 0:
            porcentaje_exito = (procesados / len(hosts)) * 100
            self.console.print(f"[yellow]📊 Tasa de éxito:[/yellow] {porcentaje_exito:.1f}%")
        
        return True

async def main():
    """Función principal de la aplicación"""
    app = InternetCheckApp()
    
    try:
        await app.ejecutar_monitoreo()
        logger.info("Monitoreo completado exitosamente")
    except KeyboardInterrupt:
        app.console.print("\n[yellow]⚠️  Monitoreo interrumpido por el usuario[/yellow]")
        logger.info("Aplicación interrumpida por el usuario")
    except Exception as e:
        app.console.print(f"[red]❌ Error inesperado: {e}[/red]")
        logger.error(f"Error inesperado en la aplicación: {e}", exc_info=True)
        return 1
    
    return 0

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
