namespace WorkbenchApi {
  export async function readProject(file:File):Promise<Model> {
    // Preserve the original JSON numeric tokens until Python checks the layout.
    const response=await fetch('/api/read-project',{method:'POST',body:file});
    const data=await response.json();
    if(!response.ok)throw Error(data.error);
    return data;
  }
  export function post(path: string, payload: unknown): Promise<Response> {
    return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  }
}
