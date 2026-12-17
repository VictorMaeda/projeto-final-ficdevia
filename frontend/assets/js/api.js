export class APIError extends Error {
  constructor(message, status, fields = {}, payload = {}) {
    super(message);
    this.status = status;
    this.fields = fields;
    this.payload = payload;
  }
}

export async function api(path, { method = 'GET', body, signal } = {}) {
  const options = { method, credentials: 'same-origin', signal, headers: { Accept: 'application/json' } };
  if (body instanceof FormData) options.body = body;
  else if (body !== undefined) { options.headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(body); }
  let response;
  try { response = await fetch(`/api${path}`, options); }
  catch (error) { if (error.name === 'AbortError') throw error; throw new APIError('Não foi possível conectar-se ao portal. Verifique sua conexão e tente novamente.', 0); }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new APIError(payload.error || 'Não foi possível concluir a operação.', response.status, payload.fields, payload);
  return payload;
}
