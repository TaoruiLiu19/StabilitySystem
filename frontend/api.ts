namespace WorkbenchApi {
  export function post(path: string, payload: unknown): Promise<Response> {
    return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  }
}
