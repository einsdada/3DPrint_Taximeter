const API_ROOT = '/api'

async function request(path, options) {
  const response = await fetch(`${API_ROOT}${path}`, options)
  const data = await response.json().catch(() => null)

  if (!response.ok) {
    const message = data?.detail
      || Object.values(data || {}).flat().join(' ')
      || '请求失败，请稍后重试。'
    throw new Error(message)
  }

  return data
}

export function fetchMaterials() {
  return request('/materials/')
}

export function calculateQuote(quote) {
  return request('/quotes/calculate/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(quote),
  })
}

export function createOrder(order) {
  const payload = new FormData()
  Object.entries(order).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== '') payload.append(key, value)
  })
  return request('/orders/', { method: 'POST', body: payload })
}
