"""Limitación de intentos de inicio de sesión fallidos (auditoría A3 de 2B-1).

Ventana deslizante en memoria, por correo normalizado y por IP de origen:

- Con ``max_fallos`` fallos de un correo dentro de la ventana, ese correo queda
  bloqueado hasta que el fallo más antiguo sale de la ventana.
- La IP tiene un umbral mayor (``max_fallos_ip``), para frenar a quien prueba
  muchos correos desde un mismo origen.
- Mientras está bloqueado, el login responde 429 sin verificar la contraseña:
  no consume Argon2 (CPU y 64 MiB por intento).
- Un acceso correcto borra los fallos de su correo.

Limitaciones conocidas (documentadas para el despliegue): el estado vive en la
memoria de cada proceso; con varios procesos o réplicas, cada uno cuenta por
separado y debe complementarse con un limitador compartido (proxy o almacén
común). Un atacante que conozca un correo puede bloquearlo temporalmente; por
eso el bloqueo es por ventana y no permanente.
"""

import threading
import time
from collections import defaultdict, deque


class LimitadorIntentos:
    def __init__(self, max_fallos: int = 5, max_fallos_ip: int = 20, ventana_segundos: float = 900,
                 reloj=time.monotonic):
        self.max_fallos = max_fallos
        self.max_fallos_ip = max_fallos_ip
        self.ventana = ventana_segundos
        self._reloj = reloj
        self._fallos: dict[str, deque[float]] = defaultdict(deque)
        self._candado = threading.Lock()

    def _purgar(self, clave: str, ahora: float) -> deque[float]:
        cola = self._fallos[clave]
        while cola and ahora - cola[0] >= self.ventana:
            cola.popleft()
        if not cola:
            self._fallos.pop(clave, None)
        return cola

    def _limites(self, email: str, ip: str | None):
        yield f"email:{email}", self.max_fallos
        if ip:
            yield f"ip:{ip}", self.max_fallos_ip

    def segundos_de_espera(self, email: str, ip: str | None) -> int:
        """0 si se permite el intento; en otro caso, segundos hasta poder reintentar."""
        ahora = self._reloj()
        espera = 0.0
        with self._candado:
            for clave, limite in self._limites(email, ip):
                cola = self._purgar(clave, ahora)
                if len(cola) >= limite:
                    espera = max(espera, self.ventana - (ahora - cola[0]))
        return int(espera) + (1 if espera > int(espera) else 0)

    def registrar_fallo(self, email: str, ip: str | None) -> None:
        ahora = self._reloj()
        with self._candado:
            for clave, _ in self._limites(email, ip):
                self._purgar(clave, ahora)
                self._fallos[clave].append(ahora)

    def registrar_exito(self, email: str) -> None:
        with self._candado:
            self._fallos.pop(f"email:{email}", None)
