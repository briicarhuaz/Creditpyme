/*
 * CreditPyme — datos DEMOSTRATIVOS del prototipo.
 * Las operaciones reproducen los casos de prueba documentados en el informe
 * (TEA-01, TEA-02, TEA-03, TEA-04 y TN-01) con sus valores verificados.
 * El prototipo NO calcula intereses, cuotas ni mora: solo muestra estos valores de referencia.
 * Nombres, RUC, documentos y correos son ficticios.
 */
window.CP_DATA = {
  fechaSistema: "16/10/2026",

  negocio: {
    id: "NEG-001",
    nombre: "Comercial Santa Rosa",
    ruc: "20601234567",
    rubro: "Bodega y distribución de abarrotes",
    representante: "Carlos Mendoza Ríos",
    estado: "Activo",
    admin: { nombre: "Carlos Mendoza", correo: "admin@santarosa.pe", iniciales: "CM" }
  },

  ciclos: {
    anterior: { nombre: "Ciclo setiembre 2026", corte: "30/09/2026", hora: "23:59", pago: "05/10/2026" },
    actual: { nombre: "Ciclo octubre 2026", corte: "30/10/2026", hora: "23:59", pago: "05/11/2026" }
  },

  productos: [
    { id: "PRD-01", tipo: "Producto", desc: "Leche evaporada entera 400 g", detalle: "Leche evaporada entera en lata de 400 g. Se vende por caja cerrada de 24 latas.", unidad: "Caja x 24 latas", marca: "Campo Real", proveedor: "Distribuidora Alimentos Andinos S.A.C.", contado: 88, credito: 95, modalidad: "Ambas", estado: "Activo", img: "leche" },
    { id: "PRD-02", tipo: "Producto", desc: "Arroz extra añejo", detalle: "Arroz extra añejo de grano largo, saco de 50 kg para reventa o consumo del negocio.", unidad: "Saco x 50 kg", marca: "Molisur", proveedor: "Molinos del Centro E.I.R.L.", contado: 165, credito: 175, modalidad: "Ambas", estado: "Activo", img: "arroz" },
    { id: "PRD-03", tipo: "Producto", desc: "Aceite vegetal 900 ml", detalle: "Aceite vegetal comestible en botella PET de 900 ml. Caja de 12 botellas.", unidad: "Caja x 12 botellas", marca: "Doraval", proveedor: "Grasas y Aceites del Perú S.A.", contado: 110, credito: 120, modalidad: "Pago único", estado: "Activo", img: "aceite" },
    { id: "PRD-04", tipo: "Producto", desc: "Azúcar rubia", detalle: "Azúcar rubia doméstica en saco de 50 kg.", unidad: "Saco x 50 kg", marca: "Dulcemar", proveedor: "Agroindustrial Norte S.A.C.", contado: 140, credito: 150, modalidad: "Ambas", estado: "Activo", img: "azucar" },
    { id: "PRD-05", tipo: "Producto", desc: "Fideos spaghetti 500 g", detalle: "Fideos spaghetti en paquete de 500 g. Caja de 20 paquetes.", unidad: "Caja x 20 paquetes", marca: "Pastanor", proveedor: "Distribuidora Alimentos Andinos S.A.C.", contado: 60, credito: 65, modalidad: "Cuotas mensuales", estado: "Activo", img: "fideos" },
    { id: "PRD-06", tipo: "Producto", desc: "Bebida gaseosa 3 L", detalle: "Bebida gaseosa sabor original en botella de 3 litros. Pack de 6 botellas.", unidad: "Pack x 6 botellas", marca: "Refresca", proveedor: "Bebidas del Sur S.A.", contado: 45, credito: 50, modalidad: "Ambas", estado: "Activo", img: "gaseosa" },
    { id: "SRV-01", tipo: "Servicio", desc: "Reparto a domicilio", detalle: "Entrega del pedido en el domicilio del cliente dentro del distrito. Se cobra por pedido.", unidad: "Servicio por pedido", marca: "—", proveedor: "", contado: 15, credito: 15, modalidad: "Pago único", estado: "Inactivo", img: "reparto" }
  ],

  clientes: [
    { id: "CLI-001", nombre: "Rosa María Quispe Huamán", doc: "43892156", correo: "rosa.quispe@correo.pe", tel: "987 654 321", estado: "Activo", situacion: "Al día",
      cond: { moneda: "PEN", limite: 6500, plazo: 6, tipoTasa: "Efectiva", tasa: "28.5000000", periodo: "Anual", capit: "—", tipoMora: "Efectiva", mora: "1.5000000", periodoMora: "Mensual", capitMora: "—", diaCorte: 30, horaCorte: "23:59", diaPago: 5 },
      utilizado: 2899.97, disponible: 3600.03, caso: "TEA-01" },
    { id: "CLI-002", nombre: "Juan Carlos Pérez Soto", doc: "41027783", correo: "jcperez@correo.pe", tel: "965 112 480", estado: "Activo", situacion: "Al día",
      cond: { moneda: "PEN", limite: 5000, plazo: 6, tipoTasa: "Efectiva", tasa: "24.0000000", periodo: "Anual", capit: "—", tipoMora: "Efectiva", mora: "1.5000000", periodoMora: "Mensual", capitMora: "—", diaCorte: 30, horaCorte: "23:59", diaPago: 5 },
      utilizado: 828.00, disponible: 4172.00, caso: "TEA-02" },
    { id: "CLI-003", nombre: "Ana Lucía Vargas Ríos", doc: "70451238", correo: "ana.vargas@correo.pe", tel: "944 201 337", estado: "Activo", situacion: "Al día",
      cond: { moneda: "PEN", limite: 5000, plazo: 6, tipoTasa: "Nominal", tasa: "24.0000000", periodo: "Anual", capit: "Mensual", tipoMora: "Nominal", mora: "12.0000000", periodoMora: "Anual", capitMora: "Mensual", diaCorte: 30, horaCorte: "23:59", diaPago: 5 },
      utilizado: 2533.28, disponible: 2466.72, caso: "TN-01" },
    { id: "CLI-004", nombre: "Lucía Fernández Torres", doc: "45678912", correo: "lucia.fernandez@correo.pe", tel: "951 336 902", estado: "Activo", situacion: "Al día",
      cond: { moneda: "PEN", limite: 3500, plazo: 6, tipoTasa: "Efectiva", tasa: "30.0000000", periodo: "Anual", capit: "—", tipoMora: "Efectiva", mora: "1.5000000", periodoMora: "Mensual", capitMora: "—", diaCorte: 30, horaCorte: "23:59", diaPago: 5 },
      utilizado: 1700.00, disponible: 1800.00, caso: "TEA-03" },
    { id: "CLI-005", nombre: "Miguel Ángel Rojas Paredes", doc: "40983361", correo: "mrojas@correo.pe", tel: "978 440 125", estado: "Activo", situacion: "Al día",
      cond: { moneda: "PEN", limite: 5000, plazo: 6, tipoTasa: "Efectiva", tasa: "18.0000000", periodo: "Anual", capit: "—", tipoMora: "Efectiva", mora: "1.5000000", periodoMora: "Mensual", capitMora: "—", diaCorte: 30, horaCorte: "23:59", diaPago: 5 },
      utilizado: 2500.00, disponible: 2500.00, caso: "TEA-04" },
    { id: "CLI-006", nombre: "Pedro Huamán Castillo", doc: "46230174", correo: "phuaman@correo.pe", tel: "930 778 214", estado: "Inactivo", situacion: "Sin deuda",
      cond: { moneda: "PEN", limite: 2000, plazo: 3, tipoTasa: "Efectiva", tasa: "24.0000000", periodo: "Anual", capit: "—", tipoMora: "Efectiva", mora: "1.5000000", periodoMora: "Mensual", capitMora: "—", diaCorte: 30, horaCorte: "23:59", diaPago: 5 },
      utilizado: 0, disponible: 0, caso: "" }
  ],

  /* Operaciones de crédito (valores de los casos de prueba del informe) */
  operaciones: [
    { id: "VCR-2026-0101", cliente: "CLI-001", fecha: "05/09/2026 10:15", ciclo: "Ciclo setiembre 2026", modalidad: "Cuotas", cuotas: 6,
      items: [["PRD-02", 8], ["PRD-01", 12], ["PRD-04", 2]], capital: 2840.00, dias: 30, capitalGracia: 2899.97, tasaPeriodo: "TEM 2.1116422 %", cuota: 519.67,
      primerVenc: "05/11/2026", estado: "Vigente", caso: "TEA-01" },
    { id: "VCR-2026-0102", cliente: "CLI-002", fecha: "12/09/2026 16:40", ciclo: "Ciclo setiembre 2026", modalidad: "Pago único", cuotas: 1,
      items: [["PRD-03", 10], ["PRD-04", 2]], capital: 1500.00, dias: 23, interes: 20.76, montoVenc: 1520.76, venc: "05/10/2026",
      pagoReal: "15/10/2026", diasMora: 10, mora: 7.57, totalPagado: 1528.33, estado: "Cancelada", caso: "TEA-02" },
    { id: "VCR-2026-0103", cliente: "CLI-003", fecha: "10/09/2026 11:05", ciclo: "Ciclo setiembre 2026", modalidad: "Cuotas", cuotas: 4,
      items: [["PRD-02", 4], ["PRD-05", 20]], capital: 2000.00, dias: 25, capitalGracia: 2033.28, tasaPeriodo: "TEM 2.0000000 %", cuota: 533.99,
      primerVenc: "05/11/2026", estado: "Vigente", caso: "TN-01" },
    { id: "VCR-2026-0104", cliente: "CLI-004", fecha: "02/10/2026 09:30", ciclo: "Ciclo octubre 2026", modalidad: "Cuotas", cuotas: 3,
      items: [["PRD-01", 10], ["PRD-06", 5]], capital: 1200.00, dias: 33, capitalGracia: 1229.21, tasaPeriodo: "TEM 2.2104451 %", cuota: 427.98,
      primerVenc: "05/12/2026", estado: "En gracia", caso: "TEA-03" },
    { id: "SOL-2026-0105", cliente: "CLI-005", fecha: "02/10/2026 12:20", ciclo: "—", modalidad: "Cuotas", cuotas: 6,
      items: [["PRD-02", 16], ["PRD-06", 8]], capital: 3200.00, estado: "Rechazada", motivo: "Excede el crédito disponible (S/ 2,500.00) en S/ 700.00", caso: "TEA-04" }
  ],

  /* Cronogramas de referencia (método francés, 30/360, ajuste en última cuota) */
  cronogramas: {
    "VCR-2026-0101": [
      [1, "05/11/2026", 2899.97, 61.24, 458.43, 519.67, 2441.54],
      [2, "05/12/2026", 2441.54, 51.56, 468.11, 519.67, 1973.43],
      [3, "05/01/2027", 1973.43, 41.67, 478.00, 519.67, 1495.43],
      [4, "05/02/2027", 1495.43, 31.58, 488.09, 519.67, 1007.34],
      [5, "05/03/2027", 1007.34, 21.27, 498.40, 519.67, 508.94],
      [6, "05/04/2027", 508.94, 10.75, 508.94, 519.69, 0.00]
    ],
    "VCR-2026-0103": [
      [1, "05/11/2026", 2033.28, 40.67, 493.32, 533.99, 1539.96],
      [2, "05/12/2026", 1539.96, 30.80, 503.19, 533.99, 1036.77],
      [3, "05/01/2027", 1036.77, 20.74, 513.25, 533.99, 523.52],
      [4, "05/02/2027", 523.52, 10.47, 523.52, 533.99, 0.00]
    ],
    "VCR-2026-0104": [
      [1, "05/12/2026", 1229.21, 27.17, 400.81, 427.98, 828.40],
      [2, "05/01/2027", 828.40, 18.31, 409.67, 427.98, 418.73],
      [3, "05/02/2027", 418.73, 9.26, 418.73, 427.99, 0.00]
    ]
  },

  /* Actividad reciente del negocio (más reciente primero) */
  actividad: [
    { tipo: "ok", titulo: "Pago de Juan Carlos Pérez Soto", meta: "VCR-2026-0102 · 10 días de atraso, incluye mora S/ 7.57 · 15/10/2026 17:42", monto: 1528.33 },
    { tipo: "warn", titulo: "Pago único vencido sin abono", meta: "VCR-2026-0102 · 05/10/2026 23:59", monto: 1520.76 },
    { tipo: "bad", titulo: "Venta rechazada a Miguel Ángel Rojas", meta: "SOL-2026-0105 · supera el crédito disponible · 02/10/2026 12:20", monto: 3200.00 },
    { tipo: "info", titulo: "Venta al crédito a Lucía Fernández Torres", meta: "VCR-2026-0104 · 3 cuotas, ciclo octubre · 02/10/2026 09:30", monto: 1200.00 },
    { tipo: "info", titulo: "Corte del ciclo setiembre 2026", meta: "3 operaciones en el listado de pago · 30/09/2026 23:59", monto: null }
  ],

  /* Administración de la plataforma */
  negocios: [
    { id: "NEG-001", nombre: "Comercial Santa Rosa", ruc: "20601234567", rubro: "Bodega y abarrotes", representante: "Carlos Mendoza Ríos", admin: "admin@santarosa.pe", alta: "01/08/2026", clientes: 6, estado: "Activo" },
    { id: "NEG-002", nombre: "Ferretería El Progreso", ruc: "20587456123", rubro: "Ferretería", representante: "Elena Salazar Quispe", admin: "gerencia@elprogreso.pe", alta: "14/08/2026", clientes: 12, estado: "Activo" },
    { id: "NEG-003", nombre: "Librería Los Andes", ruc: "10457896321", rubro: "Librería y útiles", representante: "Jorge Tello Vega", admin: "jtello@losandes.pe", alta: "22/08/2026", clientes: 4, estado: "Activo" },
    { id: "NEG-004", nombre: "Minimarket La Esquina", ruc: "20612345890", rubro: "Minimarket", representante: "Patricia Ramos León", admin: "pramos@laesquina.pe", alta: "03/09/2026", clientes: 0, estado: "Inactivo" }
  ],

  usuarios: [
    { correo: "soporte@creditpyme.pe", nombre: "Equipo CreditPyme", perfil: "Administrador de plataforma", negocio: "—", estado: "Activo", ultimo: "16/10/2026 08:02" },
    { correo: "admin@santarosa.pe", nombre: "Carlos Mendoza Ríos", perfil: "Administrador del negocio", negocio: "Comercial Santa Rosa", estado: "Activo", ultimo: "16/10/2026 09:15" },
    { correo: "gerencia@elprogreso.pe", nombre: "Elena Salazar Quispe", perfil: "Administrador del negocio", negocio: "Ferretería El Progreso", estado: "Activo", ultimo: "15/10/2026 18:40" },
    { correo: "rosa.quispe@correo.pe", nombre: "Rosa María Quispe Huamán", perfil: "Cliente", negocio: "Comercial Santa Rosa", estado: "Activo", ultimo: "14/10/2026 20:11" },
    { correo: "jcperez@correo.pe", nombre: "Juan Carlos Pérez Soto", perfil: "Cliente", negocio: "Comercial Santa Rosa", estado: "Activo", ultimo: "15/10/2026 17:30" },
    { correo: "pramos@laesquina.pe", nombre: "Patricia Ramos León", perfil: "Administrador del negocio", negocio: "Minimarket La Esquina", estado: "Inactivo", ultimo: "—" }
  ]
};
