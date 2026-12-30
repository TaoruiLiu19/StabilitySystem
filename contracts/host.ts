export type Model = Record<string,unknown>
export type Project = Model & {format:'wenxing-stability-model',schema_version:6,stability_kind:'draft'|'case'}
export interface State {
  model: Project
  changed: boolean
  revision: number
  page: number
  pages: number[]
}
export interface Host {
  url?: string
  initial?: Model
  header?: boolean
  navigation?: boolean
  changed?(state:State):void
}
export interface Controller {
  ready:Promise<State>
  state():Promise<State>
  page(index:number):Promise<State>
  load(input:Model):Promise<State>
  calculate():Promise<Model>
  export(kind:string,filters?:{circuit?:string,section?:number}):Promise<Blob>
  destroy():void
}
declare global {
  interface Window {mountStability(container:HTMLElement,options?:Host):Controller}
}
