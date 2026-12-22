const BASE=import.meta.env.VITE_API_BASE??'';
export type Token={access_token:string;refresh_token:string;token_type:string;expires_in:number};
async function req<T>(path:string,opts:RequestInit={}):Promise<T>{const t=localStorage.getItem('aegis_token');const r=await fetch(BASE+path,{...opts,headers:{'Content-Type':'application/json',...(t?{Authorization:`Bearer ${t}`}:{}),...opts.headers}});if(!r.ok)throw new Error((await r.text())||r.statusText);return r.status===204?undefined as T:r.json()}
export const api={
 register:(email:string,password:string,display_name:string)=>req<Token>('/api/v1/auth/register',{method:'POST',body:JSON.stringify({email,password,display_name})}),
 login:(email:string,password:string)=>req<Token>('/api/v1/auth/login',{method:'POST',body:JSON.stringify({email,password})}),
 revoke:()=>req<void>('/api/v1/auth/revoke',{method:'POST'}),
 chat:(content:string)=>req<any>('/api/v1/assistant/chat',{method:'POST',body:JSON.stringify({content})}),
 conversations:()=>req<any[]>('/api/v1/assistant/conversations'),
 tasks:()=>req<any[]>('/api/v1/agent/tasks'),
 createTask:(title:string,description:string)=>req<any>('/api/v1/agent/tasks',{method:'POST',body:JSON.stringify({title,description,risk_level:0})}),
 devices:()=>req<any[]>('/api/v1/devices/'),
 registerDevice:()=>req<any>('/api/v1/devices/register',{method:'POST',body:JSON.stringify({device_name:navigator.userAgent.slice(0,60),device_type:'web',platform:'web'})}),
 tools:()=>req<any>('/api/v1/tools'),
 executeTool:(tool:string,args:any={},approved=false)=>req<any>('/api/v1/tools/execute',{method:'POST',body:JSON.stringify({tool,arguments:args,approved})}),
 voiceStatus:()=>req<any>('/api/v1/voice/status'),
 health:()=>req<any>('/health')};
