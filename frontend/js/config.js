/* Configuración pública. No incluir secretos ni credenciales. */
window.CREDITPYME_CONFIG = Object.freeze({
  api: location.pathname.startsWith('/app/') ? location.origin : 'http://127.0.0.1:8000'
});
