const jsonHeaders = { 'Content-Type': 'application/json' };

async function request(path, options = {}) {
  const response = await fetch(path, { headers: jsonHeaders, ...options });
  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { message: text };
    }
  }
  if (!response.ok) {
    throw new Error(data?.error || data?.title || data?.message || `Request failed (${response.status})`);
  }
  return data;
}

export function fetchOrders() {
  return request('/api/orders');
}

export function searchOrders(query) {
  const params = new URLSearchParams({ q: query });
  return request(`/api/orders/search?${params.toString()}`);
}

export function createOrder(values) {
  return request('/api/orders', {
    method: 'POST',
    body: JSON.stringify(values)
  });
}
