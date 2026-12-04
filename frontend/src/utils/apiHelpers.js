// Unified real-time local + API data store for Veco's Restaurante (single-business architecture)
// Synchronizes Orders, Kitchen, Tables, Customers, Loyalty, Employees, Inventory, Catalog, and Analytics.
import {
  loadWheelConfigLocal,
  saveWheelConfigLocal,
  loadWheelHistoryLocal,
  saveWheelHistoryLocal,
  getTodayDateStr,
  generateCouponCode,
  pickWeightedSegment,
} from './wheelDefaults';
import {
  loadMenuIngredientsLocal,
  saveMenuIngredientsLocal,
  ensureVecosMenuMigration,
} from './menuIngredients';
import { VECOS_CATEGORIES, VECOS_PRODUCTS } from './vecosMenuData';

const KEYS = {
  BUSINESS: 'vecos_business_config',
  TABLES: 'vecos_tables',
  EMPLOYEES: 'vecos_employees',
  ORDERS: 'vecos_orders',
  CUSTOMERS: 'vecos_customers',
  LOYALTY_CONFIG: 'vecos_loyalty_config',
  LOYALTY_TX: 'vecos_loyalty_transactions',
  INVENTORY: 'vecos_inventory',
  PRODUCTS: 'vecos_custom_products',
  CATEGORIES: 'vecos_custom_categories',
  TAGS: 'vecos_custom_tags',
};

const DEFAULT_BUSINESS = {
  id: 'vecos-restaurante-id',
  nombre: "Veco's Restaurante",
  slug: 'vecos',
  email: 'sarabialuis50@gmail.com',
  plan: 'pro',
  telefono: '3017810256',
  direccion: "Zona Gastronómica — Veco's Restaurante",
  slogan: 'Sabor que te encanta — Ejecutivos, Preparados del Día, Asados, Vaqueritos y Picadas.',
  logo_url: '/images/vecos-logo.jpg',
  banner_url: '/images/hero-almuerzo.jpg',
  whatsapp_activo: true,
  whatsapp_creditos: 120,
  dual_kitchen: false,
  metodos_pago: {
    efectivo: true,
    nequi: true,
    daviplata: true,
    transferencia: true,
    tarjeta: false,
    link: false,
  },
  datos_pago: {
    nequi: { numero: '', qr_url: '' },
    daviplata: { numero: '', qr_url: '' },
    transferencia: { banco: '', numero_cuenta: '' },
    tarjeta: { link_pago: '', qr_url: '' },
    link: { llave: '', qr_url: '' },
  },
};

const DEFAULT_TABLES = [
  { id: 't-1', numero: 1, nombre: 'Mesa 1', capacidad: 4, estado: 'libre', ubicacion: 'Salón Principal', empleado_id: null },
  { id: 't-2', numero: 2, nombre: 'Mesa 2', capacidad: 4, estado: 'libre', ubicacion: 'Salón Principal', empleado_id: null },
  { id: 't-3', numero: 3, nombre: 'Mesa 3', capacidad: 2, estado: 'libre', ubicacion: 'Ventana', empleado_id: null },
  { id: 't-4', numero: 4, nombre: 'Mesa 4', capacidad: 6, estado: 'libre', ubicacion: 'Terraza', empleado_id: null },
  { id: 't-5', numero: 5, nombre: 'Mesa 5', capacidad: 4, estado: 'libre', ubicacion: 'Terraza', empleado_id: null },
  { id: 't-6', numero: 6, nombre: 'Mesa 6', capacidad: 2, estado: 'libre', ubicacion: 'Barra', empleado_id: null },
];

const DEFAULT_LOYALTY_CONFIG = {
  activo: true,
  pesos_por_punto: 1000,
  puntos_minimo_canje: 100,
  valor_punto_descuento: 50,
  nivel_bronce_min: 0,
  nivel_plata_min: 300,
  nivel_oro_min: 1000,
};

function readLS(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    if (raw !== null) return JSON.parse(raw);
  } catch (e) {}
  return typeof fallback === 'function' ? fallback() : JSON.parse(JSON.stringify(fallback));
}

function writeLS(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('vecos-data-updated', { detail: { key } }));
    }
  } catch (e) {}
}

function normalizePhone(phone) {
  return String(phone || '').replace(/\D/g, '');
}

function loadBusiness() {
  const saved = readLS(KEYS.BUSINESS, DEFAULT_BUSINESS);
  const logoOverride = typeof window !== 'undefined' ? localStorage.getItem('vecos_logo') : null;
  const bannerOverride = typeof window !== 'undefined' ? localStorage.getItem('vecos_banner') : null;
  const savedPaymentData = readLS('vecos_datos_pago', null);
  const savedPaymentMethods = readLS('vecos_metodos_pago', null);
  const savedPhone = typeof window !== 'undefined' ? localStorage.getItem('vecos_restaurant_phone') : null;
  return {
    ...DEFAULT_BUSINESS,
    ...saved,
    nombre: saved?.nombre && !/fog[oó]n/i.test(saved.nombre) ? saved.nombre : DEFAULT_BUSINESS.nombre,
    slug: 'vecos',
    logo_url: logoOverride || saved?.logo_url || DEFAULT_BUSINESS.logo_url,
    banner_url: bannerOverride || saved?.banner_url || DEFAULT_BUSINESS.banner_url,
    telefono: savedPhone || saved?.telefono || DEFAULT_BUSINESS.telefono,
    datos_pago: savedPaymentData || saved?.datos_pago || DEFAULT_BUSINESS.datos_pago,
    metodos_pago: savedPaymentMethods || saved?.metodos_pago || DEFAULT_BUSINESS.metodos_pago,
  };
}

function loadOrders() {
  const orders = readLS(KEYS.ORDERS, []);
  return Array.isArray(orders) ? orders : [];
}

function saveOrders(orders) {
  writeLS(KEYS.ORDERS, orders);
}

function loadTables() {
  const tables = readLS(KEYS.TABLES, DEFAULT_TABLES);
  return Array.isArray(tables) ? tables : [...DEFAULT_TABLES];
}

function saveTables(tables) {
  writeLS(KEYS.TABLES, tables);
}

function loadEmployees() {
  const emps = readLS(KEYS.EMPLOYEES, []);
  return Array.isArray(emps) ? emps : [];
}

function saveEmployees(emps) {
  writeLS(KEYS.EMPLOYEES, emps);
}

function loadCustomers() {
  const custs = readLS(KEYS.CUSTOMERS, []);
  return Array.isArray(custs) ? custs : [];
}

function saveCustomers(custs) {
  writeLS(KEYS.CUSTOMERS, custs);
}

function loadLoyaltyConfig() {
  return { ...DEFAULT_LOYALTY_CONFIG, ...readLS(KEYS.LOYALTY_CONFIG, DEFAULT_LOYALTY_CONFIG) };
}

function saveLoyaltyConfig(cfg) {
  writeLS(KEYS.LOYALTY_CONFIG, cfg);
}

function loadLoyaltyTx() {
  const txs = readLS(KEYS.LOYALTY_TX, []);
  return Array.isArray(txs) ? txs : [];
}

function saveLoyaltyTx(txs) {
  writeLS(KEYS.LOYALTY_TX, txs);
}

function loadInventory() {
  const inv = readLS(KEYS.INVENTORY, []);
  return Array.isArray(inv) ? inv : [];
}

function saveInventory(inv) {
  writeLS(KEYS.INVENTORY, inv);
}

// Recompute table status based on active orders
function syncTableStatuses(orders) {
  const tables = loadTables();
  const occupiedNumbers = new Set(
    orders
      .filter((o) => {
        const active = o.estado !== 'entregado' && o.estado !== 'cancelado';
        const isMesa = o.tipo === 'mesa' || o.tipo_servicio === 'mesa' || Boolean(o.mesa_numero);
        return active && isMesa && o.mesa_numero;
      })
      .map((o) => String(o.mesa_numero))
  );

  let changed = false;
  const updated = tables.map((t) => {
    const numStr = String(t.numero);
    if (occupiedNumbers.has(numStr) && t.estado !== 'ocupada') {
      changed = true;
      return { ...t, estado: 'ocupada' };
    }
    if (!occupiedNumbers.has(numStr) && t.estado === 'ocupada') {
      changed = true;
      return { ...t, estado: 'libre' };
    }
    return t;
  });

  if (changed) saveTables(updated);
}

// Automatically upsert customer & award loyalty points when a real order is created
export function syncCustomerAndPointsForOrder(order) {
  const phone = normalizePhone(order.cliente_telefono);
  if (!phone) return null;

  const customers = loadCustomers();
  const loyaltyCfg = loadLoyaltyConfig();
  const orderTotal = Number(order.total || 0);
  const pesosPorPunto = Math.max(1, Number(loyaltyCfg.pesos_por_punto || 1000));
  const earnedPoints = loyaltyCfg.activo !== false ? Math.floor(orderTotal / pesosPorPunto) : 0;

  let customer = customers.find((c) => normalizePhone(c.telefono || c.phone) === phone);
  if (customer) {
    customer.nombre = order.cliente_nombre || customer.nombre;
    customer.name = customer.nombre;
    customer.pedidos_count = Number(customer.pedidos_count || 0) + 1;
    customer.total_gastado = Number(customer.total_gastado || 0) + orderTotal;
    customer.puntos = Number(customer.puntos || 0) + earnedPoints;
    customer.points = customer.puntos;
    customer.puntos_totales = Number(customer.puntos_totales || 0) + earnedPoints;
    customer.puntos_disponibles = Number(customer.puntos_disponibles ?? customer.puntos ?? 0) + earnedPoints;
    customer.ultima_visita = order.created_at || new Date().toISOString();
    if (order.direccion && !customer.direccion) customer.direccion = order.direccion;
  } else {
    customer = {
      id: `cust-${Date.now()}`,
      nombre: order.cliente_nombre || `Cliente ${phone.slice(-4)}`,
      name: order.cliente_nombre || `Cliente ${phone.slice(-4)}`,
      telefono: phone,
      phone,
      direccion: order.direccion || '',
      puntos: earnedPoints,
      points: earnedPoints,
      puntos_totales: earnedPoints,
      puntos_disponibles: earnedPoints,
      total_gastado: orderTotal,
      pedidos_count: 1,
      ultima_visita: order.created_at || new Date().toISOString(),
      created_at: new Date().toISOString(),
    };
    customers.unshift(customer);
  }
  saveCustomers(customers);

  if (earnedPoints > 0) {
    const txs = loadLoyaltyTx();
    txs.unshift({
      id: `tx-${Date.now()}`,
      customer_id: customer.id,
      telefono: phone,
      cliente_nombre: customer.nombre,
      tipo: 'ganados',
      puntos: earnedPoints,
      descripcion: `Pedido #${order.numero_orden || order.id}`,
      created_at: order.created_at || new Date().toISOString(),
    });
    saveLoyaltyTx(txs.slice(0, 200));
  }

  return customer;
}

// Public helper so /menu and LandingPage create real orders that interlock with ALL modules
export function registerRealOrder(orderInput) {
  const orders = loadOrders();
  const normalizedTipo =
    orderInput.tipo ||
    (orderInput.tipo_servicio === 'domicilio'
      ? 'delivery'
      : orderInput.tipo_servicio === 'recoger' || orderInput.tipo_servicio === 'para_llevar'
        ? 'takeaway'
        : orderInput.tipo_servicio || 'delivery');

  const newOrder = {
    id: orderInput.id || `VEC-${Date.now().toString().slice(-5)}`,
    numero_orden: orderInput.numero_orden || orderInput.id || `VEC-${Date.now().toString().slice(-5)}`,
    estado: orderInput.estado || 'pendiente',
    created_at: orderInput.created_at || new Date().toISOString(),
    ...orderInput,
    tipo: normalizedTipo,
  };

  orders.unshift(newOrder);
  saveOrders(orders);
  syncCustomerAndPointsForOrder(newOrder);
  syncTableStatuses(orders);
  return newOrder;
}

function parseBody(data) {
  if (!data) return {};
  if (typeof data === 'string') {
    try {
      return JSON.parse(data);
    } catch {
      return {};
    }
  }
  return data;
}

const BROKEN_LEGACY_IMAGES = new Set([
  '/images/churrasco.png',
  '/images/pechuga.png',
  '/images/jugo_maracuya.png',
  '/images/flan_caramelo.png',
  '/images/cazuela_frijoles.png',
]);

export function pickFallbackFoodImage(nombre = '') {
  const nameLower = String(nombre || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');

  if (/marisco|camaron|pescado|salmon|ceviche|pulpo|langostin|atun|mojarra|trucha|calamar/.test(nameLower)) {
    return 'https://images.unsplash.com/photo-1559737558-2f5a35f4523b?w=800&q=80';
  }
  if (/pollo|pechuga|alita/.test(nameLower)) return '/images/plato-pollo.jpg';
  if (/sancocho|cazuela|sopa|ajiaco|frijol|caldo|mondongo/.test(nameLower)) return '/images/plato-cazuela.jpg';
  if (/jugo|limonada|bebida|maracuya|gaseosa|agua|te|cafe|batido/.test(nameLower)) {
    return 'https://images.unsplash.com/photo-1513558161293-cdaf765ed2fd?w=800&q=80';
  }
  if (/flan|postre|dulce|torta|helado|brownie|cheesecake|tres leches/.test(nameLower)) {
    return 'https://images.unsplash.com/photo-1551024506-0bccd828d307?w=800&q=80';
  }
  if (/ensalada|bowl|vegano|vegetariano|quinua/.test(nameLower)) {
    return 'https://images.unsplash.com/photo-1540420773420-3366772f4999?w=800&q=80';
  }
  if (/hamburguesa|burger/.test(nameLower)) {
    return 'https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=800&q=80';
  }
  if (/costilla|bbq|cerdo|lomo/.test(nameLower)) {
    return 'https://images.unsplash.com/photo-1544025162-d76694265947?w=800&q=80';
  }
  return '/images/hero-almuerzo.jpg';
}

const LEGACY_TAG_MAP = {
  'MÁS PEDIDO': 'Más Vendido',
  'FAVORITO': 'Más Vendido',
  'ESPECIALIDAD': 'Recomendado',
  'IMPERDIBLE': 'Recomendado',
  'CORTE PREMIUM': 'Recomendado',
  'OFERTA': 'Oferta',
  'BALANCEADO': 'Nuevo',
  'FROZEN': 'Nuevo',
  'LIGERO': '',
  'FRESCO': '',
  'SOLO JUE-DOM': '',
  'FIN DE SEMANA': '',
  'TRADICIONAL': '',
  'AL CARBÓN': '',
  'REFRESCANTE': '',
  'NATURAL': '',
  'POSTRE': '',
  'ARTESANAL': '',
};

export function repairProductImages(products) {
  if (!Array.isArray(products)) return products;
  let changed = false;
  const repaired = products.map((p) => {
    let next = p;
    const rawImg = next.imagen_url || next.imagen || '';
    if (BROKEN_LEGACY_IMAGES.has(rawImg)) {
      changed = true;
      const fixed = pickFallbackFoodImage(next.nombre);
      next = { ...next, imagen: fixed, imagen_url: fixed };
    } else if (next.imagen_url && !next.imagen) {
      changed = true;
      next = { ...next, imagen: next.imagen_url };
    } else if (next.imagen && !next.imagen_url) {
      changed = true;
      next = { ...next, imagen_url: next.imagen };
    }

    if (next.etiqueta && Object.prototype.hasOwnProperty.call(LEGACY_TAG_MAP, next.etiqueta)) {
      changed = true;
      next = { ...next, etiqueta: LEGACY_TAG_MAP[next.etiqueta] };
    }
    return next;
  });
  if (changed) {
    writeLS(KEYS.PRODUCTS, repaired);
  }
  return repaired;
}

function loadProductsFromStorage() {
  ensureVecosMenuMigration();
  try {
    const saved = localStorage.getItem(KEYS.PRODUCTS);
    if (saved) {
      const parsed = JSON.parse(saved);
      if (Array.isArray(parsed) && parsed.length > 0) {
        return repairProductImages(parsed);
      }
    }
  } catch (e) {}
  return repairProductImages(JSON.parse(JSON.stringify(VECOS_PRODUCTS)));
}

function computeRealAnalytics() {
  const orders = loadOrders();
  const tables = loadTables();
  const customers = loadCustomers();
  const products = loadProductsFromStorage();
  const inventory = loadInventory();

  const validOrders = orders.filter((o) => o.estado !== 'cancelado');
  const todayStr = new Date().toISOString().slice(0, 10);
  const todayOrders = validOrders.filter((o) => String(o.created_at || '').slice(0, 10) === todayStr);

  const ventasTotal = validOrders.reduce((acc, o) => acc + Number(o.total || 0), 0);
  const pedidosTotal = validOrders.length;
  const domiciliosTotal = validOrders.filter((o) => o.tipo === 'delivery' || o.tipo_servicio === 'domicilio').length;
  const mesaPedidosTotal = validOrders.filter((o) => o.tipo === 'mesa' || o.tipo_servicio === 'mesa').length;
  const llevarPedidosTotal = validOrders.filter((o) => o.tipo === 'takeaway' || o.tipo_servicio === 'recoger' || o.tipo_servicio === 'llevar').length;
  const ventasHoy = todayOrders.reduce((acc, o) => acc + Number(o.total || 0), 0);
  const pedidosHoy = todayOrders.length;
  const pedidosActivos = orders.filter((o) => o.estado !== 'entregado' && o.estado !== 'cancelado').length;
  const mesasOcupadas = tables.filter((t) => t.estado === 'ocupada').length;
  const puntosTotal = customers.reduce((acc, c) => acc + Number(c.puntos_disponibles ?? c.puntos ?? 0), 0);
  const productosAgotados = products.filter((p) => p.disponible === false || p.available === false).length;

  // Accounting breakdown (Icopor, Discounts, Inventory Value, Payment Methods, Channels, Top Dishes, Categories)
  const icoporRecaudado = validOrders.reduce((acc, o) => acc + Number(o.icopor_total || 0), 0);
  const descuentosCupones = validOrders.reduce((acc, o) => acc + Number(o.descuento_cupon || 0), 0);
  const valorInventario = inventory.reduce((acc, i) => acc + Number(i.stock_actual || 0) * Number(i.costo_unitario || 0), 0);
  const insumosStockBajo = inventory.filter((i) => Number(i.stock_actual || 0) <= Number(i.stock_minimo || 5) && Number(i.stock_minimo || 0) > 0).length;

  const paymentMap = { efectivo: 0, nequi: 0, daviplata: 0, transferencia: 0 };
  const paymentCountMap = { efectivo: 0, nequi: 0, daviplata: 0, transferencia: 0 };
  const channelSalesMap = { domicilio: 0, mesa: 0, llevar: 0 };
  const productSalesMap = {};
  const categoryLookup = {};
  products.forEach((p) => {
    if (p.nombre) categoryLookup[p.nombre.toLowerCase()] = p.categoria || 'General';
  });
  const categorySalesMap = {};
  const hourBuckets = {};

  validOrders.forEach((o) => {
    const tot = Number(o.total || 0);
    const mp = String(o.metodo_pago || 'efectivo').toLowerCase();
    const keyMp = paymentMap[mp] !== undefined ? mp : 'efectivo';
    paymentMap[keyMp] += tot;
    paymentCountMap[keyMp] += 1;

    if (o.tipo === 'mesa' || o.tipo_servicio === 'mesa') {
      channelSalesMap.mesa += tot;
    } else if (o.tipo === 'takeaway' || o.tipo_servicio === 'recoger' || o.tipo_servicio === 'llevar') {
      channelSalesMap.llevar += tot;
    } else {
      channelSalesMap.domicilio += tot;
    }

    if (o.created_at) {
      const hr = new Date(o.created_at).getHours();
      const label = `${String(hr).padStart(2, '0')}:00`;
      hourBuckets[label] = (hourBuckets[label] || 0) + 1;
    }

    (o.items || []).forEach((it) => {
      const name = it.nombre || 'Plato';
      const qty = Number(it.cantidad || 1);
      const unit = Number(it.precio_unitario || it.precio || 0);
      const lineTotal = qty * unit;
      if (!productSalesMap[name]) {
        productSalesMap[name] = { nombre: name, unidades: 0, ingresos: 0 };
      }
      productSalesMap[name].unidades += qty;
      productSalesMap[name].ingresos += lineTotal;

      const baseName = name.split(' (')[0].toLowerCase();
      const cat = categoryLookup[name.toLowerCase()] || categoryLookup[baseName] || 'Ejecutivos';
      if (!categorySalesMap[cat]) {
        categorySalesMap[cat] = { categoria: cat, unidades: 0, ingresos: 0 };
      }
      categorySalesMap[cat].unidades += qty;
      categorySalesMap[cat].ingresos += lineTotal;
    });
  });

  const topPlatos = Object.values(productSalesMap)
    .sort((a, b) => b.ingresos - a.ingresos)
    .slice(0, 8);

  const ventasPorCategoria = Object.values(categorySalesMap).sort((a, b) => b.ingresos - a.ingresos);

  const dayNames = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];
  const ultimos7Dias = [];
  const dailyStats = [];

  for (let i = 6; i >= 0; i--) {
    const d = new Date(Date.now() - i * 86400000);
    const key = d.toISOString().slice(0, 10);
    const dayOrders = validOrders.filter((o) => String(o.created_at || '').slice(0, 10) === key);
    const daySales = dayOrders.reduce((acc, o) => acc + Number(o.total || 0), 0);
    ultimos7Dias.push({
      fecha: d.toISOString(),
      total_ventas: daySales,
      total_pedidos: dayOrders.length,
    });
    dailyStats.push({
      date: dayNames[d.getDay()],
      ventas: daySales,
      pedidos: dayOrders.length,
    });
  }

  return {
    ventas_total: ventasTotal,
    pedidos_total: pedidosTotal,
    domicilios_total: domiciliosTotal,
    mesa_pedidos_total: mesaPedidosTotal,
    llevar_pedidos_total: llevarPedidosTotal,
    mesas_ocupadas: mesasOcupadas,
    mesas_totales: tables.length,
    clientes_total: customers.length,
    puntos_total: puntosTotal,
    mensajes_total: pedidosTotal,
    ticket_promedio_total: pedidosTotal > 0 ? Math.round(ventasTotal / pedidosTotal) : 0,
    productos_agotados: productosAgotados,
    insumos_stock_bajo: insumosStockBajo,
    valor_inventario: valorInventario,
    icopor_recaudado: icoporRecaudado,
    descuentos_cupones: descuentosCupones,
    pagos_desglose: paymentMap,
    pagos_conteo: paymentCountMap,
    canales_ventas: channelSalesMap,
    top_platos: topPlatos,
    ventas_por_categoria: ventasPorCategoria,
    horas_pico: hourBuckets,
    ventas_hoy: ventasHoy,
    pedidos_hoy: pedidosHoy,
    pedidos_activos: pedidosActivos,
    ticket_promedio: pedidosHoy > 0 ? Math.round(ventasHoy / pedidosHoy) : (pedidosTotal > 0 ? Math.round(ventasTotal / pedidosTotal) : 0),
    clientes_activos: customers.length,
    ultimos_7_dias: ultimos7Dias,
    daily_stats: dailyStats,
  };
}

function readFileAsDataUrl(file) {
  return new Promise((resolve) => {
    if (!file || typeof FileReader === 'undefined') {
      resolve('/images/hero-almuerzo.jpg');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || '/images/hero-almuerzo.jpg'));
    reader.onerror = () => resolve('/images/hero-almuerzo.jpg');
    reader.readAsDataURL(file);
  });
}

function resolveBackendApiBase(config) {
  const raw =
    (config && config.baseURL && config.baseURL !== '/api' ? config.baseURL : '') ||
    (import.meta.env &&
      (import.meta.env.VITE_API_URL ||
        import.meta.env.VITE_BACKEND_URL ||
        import.meta.env.REACT_APP_BACKEND_URL)) ||
    (typeof window !== 'undefined' && window.location.hostname === 'vecosapp-1.onrender.com'
      ? 'https://vecosapp.onrender.com/api'
      : '/api');
  const trimmed = String(raw || '/api').replace(/\/+$/, '');
  return trimmed.endsWith('/api') ? trimmed : `${trimmed}/api`;
}

async function fetchRemoteOrders(url) {
  try {
    const res = await window.fetch(url, {
      method: 'GET',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) return null;
    const json = await res.json();
    return Array.isArray(json) ? json : null;
  } catch {
    return null;
  }
}

function mergeRemoteAndLocalOrders(remoteOrders, localOrders, ascending = false) {
  const seenIds = new Set();
  const seenSeqs = new Set();
  const merged = [];

  for (const o of remoteOrders || []) {
    const idKey = o.id ? String(o.id) : null;
    const seqKey = o.numero_secuencial ? String(o.numero_secuencial) : null;
    if (idKey) seenIds.add(idKey);
    if (seqKey) seenSeqs.add(seqKey);
    merged.push(o);
  }

  for (const o of localOrders || []) {
    const idKey = o.id ? String(o.id) : null;
    const seqKey = o.numero_secuencial ? String(o.numero_secuencial) : null;
    const orderNumDigits = String(o.numero_orden || o.id || '').replace(/\D/g, '');
    if (idKey && seenIds.has(idKey)) continue;
    if (seqKey && seenSeqs.has(seqKey)) continue;
    if (orderNumDigits && seenSeqs.has(orderNumDigits)) continue;
    if (idKey) seenIds.add(idKey);
    if (seqKey) seenSeqs.add(seqKey);
    merged.push(o);
  }

  return merged.sort((a, b) => {
    const diff = new Date(a.created_at || 0) - new Date(b.created_at || 0);
    return ascending ? diff : -diff;
  });
}
