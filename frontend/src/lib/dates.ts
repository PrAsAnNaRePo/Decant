export function startOfDay(value: string) {
  return new Date(`${value}T00:00:00`).toISOString()
}

export function endOfDay(value: string) {
  return new Date(`${value}T23:59:59.999`).toISOString()
}
