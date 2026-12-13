/* Share and canonical-link helpers for individual Glitch Kitty News articles. */
(() => {
  "use strict";
  const canonicalUrl=()=>{
    const canonical=document.querySelector('link[rel="canonical"]');
    return canonical?.href||window.location.href;
  };
  const pageTitle=()=>document.querySelector('meta[property="og:title"]')?.content||document.title;
  const message=key=>{
    const ru=document.documentElement.lang.toLowerCase().startsWith("ru");
    const messages={
      copied:ru?"Ссылка скопирована":"Link copied",
      failed:ru?"Не удалось скопировать ссылку. Скопируй адрес из строки браузера.":"Could not copy the link. Copy the address from your browser.",
      shared:ru?"Готово к отправке":"Ready to share"
    };
    return messages[key];
  };
  const shareUrls=()=>{
    const url=encodeURIComponent(canonicalUrl());
    const title=encodeURIComponent(pageTitle());
    return{
      facebook:"https://www.facebook.com/sharer/sharer.php?u="+url,
      vk:"https://vk.com/share.php?url="+url+"&title="+title,
      telegram:"https://t.me/share/url?url="+url+"&text="+title,
      whatsapp:"https://api.whatsapp.com/send?text="+title+"%20"+url,
      x:"https://twitter.com/intent/tweet?url="+url+"&text="+title
    };
  };
  const announce=text=>{
    const status=document.querySelector("[data-share-status]");
    if(status)status.textContent=text;
  };
  async function copyCurrentLink(){
    const value=canonicalUrl();
    try{
      if(navigator.clipboard&&window.isSecureContext){
        await navigator.clipboard.writeText(value);
      }else{
        const field=document.createElement("textarea");
        field.value=value;
        field.setAttribute("readonly","");
        field.style.position="fixed";
        field.style.opacity="0";
        document.body.append(field);
        field.select();
        const copied=document.execCommand("copy");
        field.remove();
        if(!copied)throw new Error("Clipboard fallback failed");
      }
      announce(message("copied"));
      return true;
    }catch(error){
      announce(message("failed"));
      return false;
    }
  }
  function initialize(){
    const urls=shareUrls();
    document.querySelectorAll("[data-share]").forEach(link=>{
      const platform=link.getAttribute("data-share");
      if(urls[platform]){
        link.href=urls[platform];
        link.target="_blank";
        link.rel="noopener noreferrer";
      }
    });
    const nativeButton=document.querySelector("[data-share-native]");
    if(nativeButton&&typeof navigator.share!=="function")nativeButton.hidden=true;
    nativeButton?.addEventListener("click",async()=>{
      try{
        await navigator.share({title:pageTitle(),url:canonicalUrl()});
        announce(message("shared"));
      }catch(error){
        if(error?.name!=="AbortError")announce(message("failed"));
      }
    });
    document.querySelectorAll("[data-copy-link]").forEach(button=>{
      button.addEventListener("click",copyCurrentLink);
    });
  }
  window.GlitchKittyNewsShare={canonicalUrl,pageTitle,copyCurrentLink,shareUrls};
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",initialize,{once:true});
  else initialize();
})();
