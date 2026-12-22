import React,{useEffect,useRef,useState} from 'react';import{createRoot}from'react-dom/client';import{api}from'./api';import'./style.css';
declare global{interface Window{google?:any}}
const GOOGLE_CLIENT_ID=import.meta.env.VITE_GOOGLE_CLIENT_ID??'';
function App(){const[authed,setAuthed]=useState(!!localStorage.getItem('aegis_token'));const[tab,setTab]=useState('home');const[msg,setMsg]=useState('');const[items,setItems]=useState<any[]>([]);const[err,setErr]=useState('');const[state,setState]=useState('idle');const googleBtn=useRef<HTMLDivElement>(null);
async function onGoogleCredential(credential:string){try{const t=await api.google(credential);localStorage.setItem('aegis_token',t.access_token);setAuthed(true)}catch(e:any){setErr(e.message)}}
useEffect(()=>{if(authed||!GOOGLE_CLIENT_ID)return;const render=()=>{window.google?.accounts.id.initialize({client_id:GOOGLE_CLIENT_ID,callback:(r:any)=>onGoogleCredential(r.credential)});if(googleBtn.current)window.google?.accounts.id.renderButton(googleBtn.current,{theme:'filled_blue',size:'large',text:'continue_with',width:320})};
if(window.google){render()}else{const s=document.createElement('script');s.src='https://accounts.google.com/gsi/client';s.async=true;s.onload=render;s.onerror=()=>setErr('Google sign-in failed to load');document.head.appendChild(s)}},[authed]);
async function load(){try{setItems(tab==='tasks'?await api.tasks():tab==='devices'?await api.devices():await api.conversations())}catch(e:any){setErr(e.message)}}
useEffect(()=>{if(authed)load()},[authed,tab]);
async function send(){setState('thinking');try{await api.chat(msg);setMsg('');setState('success');load()}catch(e:any){setErr(e.message);setState('error')}}
if(!authed)return <main className="phone"><div className={`orb ${state}`}/><h1>AEGIS</h1><p>Autonomous Executive & General Intelligence System</p>{err&&<p className="err">{err}</p>}{GOOGLE_CLIENT_ID?<div ref={googleBtn} aria-label="Continue with Google"/>:<><button disabled>Continue with Google</button><p className="err">Google sign-in not configured: set VITE_GOOGLE_CLIENT_ID (web client ID) and backend GOOGLE_CLIENT_ID.</p></>}</main>;
return <main className="phone"><header><div className={`orb small ${state}`}/><div><h1>AEGIS</h1><small>{state} · backend wired</small></div><button className="ghost" onClick={async()=>{await api.revoke().catch(()=>{});localStorage.removeItem('aegis_token');setAuthed(false)}}>Logout</button></header>
{tab==='home'&&<section><h2>How can I help?</h2><textarea value={msg} onChange={e=>{setMsg(e.target.value);setState('listening')}} placeholder="Ask AEGIS…"/><button onClick={send}>Send</button></section>}
{tab==='chat'&&<section><h2>Conversations</h2>{items.map(i=><article key={i.id}>{i.title||'Conversation'} · {i.message_count} messages</article>)}</section>}
{tab==='tasks'&&<section><h2>Tasks</h2><button onClick={async()=>{await api.createTask('New task','Created from AEGIS frontend');load()}}>Create task</button>{items.map(i=><article key={i.id}>{i.title} — {i.status} · risk {i.risk_level}</article>)}</section>}
{tab==='devices'&&<section><h2>Devices</h2><button onClick={async()=>{await api.registerDevice();load()}}>Register this device</button>{items.map(i=><article key={i.id}>{i.device_name} — {i.device_status}</article>)}</section>}
{err&&<p className="err">{err}</p>}<nav>{['home','chat','tasks','devices'].map(t=><button key={t} className={tab===t?'active':'ghost'} onClick={()=>setTab(t)}>{t}</button>)}</nav></main>}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
