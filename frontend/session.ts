// No DOM, dialog or transport access. Each window owns one independent session.
class WorkbenchSession {
  private input: Model = {};
  private calculation: {snapshot: Model; response: CalculationResponse}|null = null;
  private generation = 0;
  private edits = 0;
  private navigation = 0;
  private dirty = false;
  private location: ProjectLocation|null = null;
  private busy = false;
  axleCountPending = false;

  get model(){return this.input}
  get result(){return this.calculation?.response ?? null}
  get resultModel(){return this.calculation?.snapshot ?? null}
  get revision(){return this.generation}
  get editVersion(){return this.edits}
  get navigationId(){return this.navigation}
  get changed(){return this.dirty}
  get projectLocation(){return this.location}
  get projectBusy(){return this.busy}

  replaceModel(input: Model, location = this.location){
    this.input = input;
    this.location = location;
    this.axleCountPending = false;
  }

  nextNavigation(){return ++this.navigation}
  beginCalculation(){return ++this.generation}

  acceptCalculation(revision: number, snapshot: Model, response: CalculationResponse){
    if(revision !== this.generation)return false;
    this.calculation = {snapshot, response};
    return true;
  }

  invalidate(edited: boolean){
    this.generation++;
    this.edits++;
    this.dirty = edited;
    this.calculation = null;
  }

  saved(location: ProjectLocation, observed: number, coefficient: number){
    this.location = location;
    if(observed === this.edits){
      this.input.k1 = coefficient;
      this.dirty = false;
    }
  }

  async projectAction(work:()=>Promise<void>){
    if(this.busy)return;
    this.busy = true;
    try {await work()} finally {this.busy = false}
  }
}

class DrawingCache {
  private generation = 0;
  private readonly urls = new Map<string,string>();
  private readonly pending = new Map<string,Promise<Blob>>();
  constructor(private readonly objects: Pick<typeof URL,'createObjectURL'|'revokeObjectURL'>){}
  get token(){return this.generation}
  get pendingCount(){return this.pending.size}
  get(key:string){return this.urls.get(key)}

  clear(){
    this.generation++;
    this.urls.forEach(url=>this.objects.revokeObjectURL(url));
    this.urls.clear();
    this.pending.clear();
  }

  async load(key:string, token:number, request:()=>Promise<Blob>):Promise<string|undefined>{
    if(token!==this.generation)return;
    const cached=this.get(key);
    if(cached)return cached;
    const promise=this.pending.get(key)??request();
    this.pending.set(key,promise);
    try {
      const blob=await promise;
      if(token!==this.generation)return;
      const url=this.get(key)??this.objects.createObjectURL(blob);
      this.urls.set(key,url);
      return url;
    } finally {
      if(this.pending.get(key)===promise)this.pending.delete(key);
    }
  }
}
