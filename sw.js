const CACHE='xjtu-info-shell-20001'
const root=self.registration.scope
const home=new URL('index.html',root).href
self.addEventListener('install',e=>e.waitUntil((async()=>{
 const c=await caches.open(CACHE)
 const res=await fetch(home,{cache:'reload'})
 if(!res.ok)throw Error('shell unavailable')
 await c.put(home,res)
 await self.skipWaiting()
})()))
self.addEventListener('activate',e=>e.waitUntil((async()=>{
 for(const key of await caches.keys()){
  if((/^xjtu-info-v[0-9]+$/.test(key)||key.startsWith('xjtu-info-shell-'))&&key!==CACHE)await caches.delete(key)
 }
 await self.clients.claim()
})()))
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url)
 if(e.request.method!=='GET'||e.request.mode!=='navigate'||![home,root,new URL('offline.html',root).href].includes(u.origin+u.pathname))return
 e.respondWith((async()=>{
  const c=await caches.open(CACHE)
  const ctl=new AbortController(),t=setTimeout(()=>ctl.abort(),6500)
  try{
   const res=await fetch(e.request,{cache:'no-store',signal:ctl.signal})
   if(!res.ok)throw Error('unavailable')
   if(!u.pathname.endsWith('offline.html'))await c.put(home,res.clone()).catch(()=>{})
   return res
  }catch{return (await c.match(home))||Response.error()}
  finally{clearTimeout(t)}
 })())
})
