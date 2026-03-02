# Pulse Server Simulation

Simulación de recepción de un **pulso** y registro en un servidor con **fecha/hora del servidor** y una **referencia**.

## Qué hace

- `POST /pulses`: recibe un evento (pulso), valida campos, asigna `server_time_iso` (UTC) y lo guarda en SQLite.
- `GET /pulses`: lista los pulsos registrados.
- `simulate_client.py`: envía pulsos para probar.

## Ejecutar

1) Crear entorno e instalar dependencias:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2) Levantar servidor:

```bash
python -m uvicorn main:app --reload
```

3) Simular envío de pulsos:

```bash
python simulate_client.py --count 3 --interval 0.5
```

4) Ver registros:

- Abrir en el navegador:

`http://127.0.0.1:8000/pulses`

## Formato del pulso (entrada)

```json
{
  "node_id": "node-01",
  "reference": "ABC-123",
  "payload": {"any": "data"}
}
```

## Nota de API Key (opcional)

Si el cliente envía header `X-API-Key`, el servidor lo valida contra el valor fijo en `main.py` (`API_KEY`).
Si no envías ese header, no valida.
