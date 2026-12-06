"use strict";
(()=>{
const $=id=>document.getElementById(id);
let token="",uid=0,state=null,drafts=[],page="home",busy=false,lang="ru",folder="",timer,version=0,detail=null;
const tr=(r,e)=>lang==="ru"?r:e;
const fmt=n=>Number(n||0).toLocaleString(lang==="ru"?"ru-RU":"en-US");
const date=t=>new Date(t*1000).toLocaleString(lang==="ru"?"ru-RU":"en-US");
const currency=c=>c==="gram"?"GRAM":"Stars";
const h=(tag,cls,...children)=>{const e=document.createElement(tag);if(cls)e.className=cls;for(const x of children.flat(Infinity)){if(x===null||x===undefined)continue;e.append(x instanceof Node?x:document.createTextNode(String(x)))}return e};
const btn=(label,fn,cls="")=>{const b=h("button",cls,label);b.type="button";b.onclick=()=>Promise.resolve().then(fn).catch(e=>toast(e.message));return b};
const panel=(title,...body)=>h("section","panel",h("h2","",title),body);
const row=(...body)=>h("div","row",body);
const buttons=(...body)=>h("div","buttons",body);
const note=s=>h("p","muted",s);
const empty=s=>h("p","empty",s);
const title=(r,e)=>h("h1","",tr(r,e));
const price=(c,a)=>fmt(a)+" "+currency(c)+" · ≈ "+(c==="gram"?a*0.02:a*0.004).toFixed(2)+" USD (demo)";
const errors={401:["Подключите аккаунт заново в Powergram.","Reconnect your account in Powergram."],403:["Нет доступа или действие запрещено.","Access denied or action prohibited."],404:["Объект не найден.","Not found."],409:["Операция недоступна: проверьте баланс, владельца или цену.","Operation unavailable: check balance, owner or price."],429:["Слишком много запросов.","Too many requests."]};
function toast(s){$("toast").textContent=s;$("toast").classList.add("show");clearTimeout(timer);timer=setTimeout(()=>$("toast").classList.remove("show"),5000)}
async function api(path,method="GET",body){
    if(!token)throw Error(tr("Подключите PowerNFT через бота.","Connect PowerNFT via bot."));
    const r=await fetch(path,{method,headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body),cache:"no-store"});
    const d=await r.json().catch(()=>({}));
    if(!r.ok){const e=errors[r.status];throw Error((e?tr(...e):tr("Ошибка сервера","Server error"))+(typeof d.detail==="string"?" · "+d.detail:""))}
    return d;
}
function nonce(){const a=new Uint8Array(24);crypto.getRandomValues(a);return Array.from(a,x=>x.toString(16).padStart(2,"0")).join("")}
async function refresh(renderAfter=true){
    if(!token)return;
    const generation=++version;
    const data=await api("/v2/studio");
    if(generation!==version)return;
    if(data.uid!==uid){state=null;token="";throw Error("Account mismatch")}
    state=data;lang=data.settings.language;document.documentElement.lang=lang;
    let theme=data.settings.theme;
    if(theme==="system")theme=matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";
    document.body.dataset.theme=theme;
    if(renderAfter)render();
}
async function act(op,params={},requestId=nonce()){
    if(busy)throw Error(tr("Операция выполняется.","Operation in progress."));
    busy=true;
    try{const r=await api("/v2/studio/action","POST",{nonce:requestId,op,...params});await refresh(false);return r}
    finally{busy=false}
}
function action(op,params={}){return async()=>{await act(op,params);render();toast(tr("Готово","Done"))}}
function confirmAction(label,op,params){return()=>modal(label,[],async()=>{await act(op,params);render()})}
function modal(label,fields,submit){
    const d=$("dialog");if(d.open)d.close();
    $("modal-title").textContent=label;$("fields").replaceChildren();$("modal-error").textContent="";
    $("cancel").textContent=tr("Отмена","Cancel");$("submit").textContent=tr("Подтвердить","Confirm");$("submit").disabled=false;
    const inputs={};let id=nonce();
    for(const f of fields){
        let e;
        if(f.type==="select"){
            e=h("select","");for(const [v,t] of f.options){const o=h("option","",t);o.value=v;e.append(o)}e.value=String(f.value??f.options[0]?.[0]??"");
        }else if(f.type==="textarea"){e=h("textarea","");e.value=f.value??"";if(f.max)e.maxLength=f.max}
        else{e=h("input","");e.type=f.type||"text";if(e.type==="checkbox")e.checked=!!f.value;else e.value=f.value??"";if(f.min!==undefined)e.min=f.min;if(f.max!==undefined){if(e.type==="number")e.max=f.max;else e.maxLength=f.max}if(f.step)e.step=f.step}
        if(f.readonly)e.readOnly=true;
        if(f.required)e.required=true;
        const l=h("label",f.type==="checkbox"?"check":"",f.type==="checkbox"?[e,f.label]:[f.label,e]);
        $("fields").append(l);inputs[f.key]={e,f};
    }
    $("form").onsubmit=async ev=>{
        ev.preventDefault();if(busy)return;$("submit").disabled=true;$("modal-error").textContent="";
        try{
            const data={};for(const [key,{e,f}] of Object.entries(inputs))data[key]=f.type==="checkbox"?e.checked:f.type==="number"?Number(e.value):e.value;
            await submit(data,id);d.close();toast(tr("Готово","Done"))
        }catch(e){$("modal-error").textContent=e.message}
        finally{$("submit").disabled=false}
    };
    d.showModal();
}
$("cancel").onclick=()=>$("dialog").close();
function field(key,label,value="",type="text",max=undefined){return {key,label,value,type,max}}
function num(key,label,value=0,min=0,max=100000000){return {key,label,value,type:"number",min,max,step:1,required:true}}
function check(key,label,value=false){return {key,label,value,type:"checkbox"}}
function select(key,label,options,value){return {key,label,type:"select",options,value}}
const currencies=()=>[["stars","Stars (demo)"],["gram","GRAM (demo)"]];
const themes=()=>[["system",tr("Системная","System")],["dark",tr("Тёмная","Dark")],["light",tr("Светлая","Light")],["ocean",tr("Океан","Ocean")]];
function validId(n){if(!Number.isSafeInteger(n)||n<=0)throw Error("Invalid Telegram ID");return n}
function nav(){const tabs=[["home","⌂",tr("Главная","Home")],["items","◆",tr("NFT","NFTs")],["market","⇄",tr("Рынок","Market")],["social","◉",tr("Социальное","Social")],["settings","⚙",tr("Профиль","Profile")]];
    if(state?.admin)tabs.push(["admin","⚑",tr("Админ","Admin")]);
    $("nav").replaceChildren(...tabs.map(([k,icon,label])=>{const b=btn("",()=>go(k),page===k?"active":"");b.append(h("span","",icon),label);return b}))
}
async function go(k){page=k;detail=null;render();if(k==="social")return loadSocial();if(k==="admin")return loadAdmin()}
function render(){
    nav();if(!state)return;
    $("notice").textContent=tr("DEMO · Только Powergram · Нет реальной стоимости или активов Telegram","DEMO · Powergram only · No cash value or Telegram assets");
    const pages={home,items,market,settings,social,admin,profile:profilePage,channel:channelPage,messages:messagesPage,history};
    $("main").replaceChildren(...(pages[page]||home)());
}
function home(){
    const s=state.settings;
    const status=state.items.find(i=>i.id===s.status);
    return [h("section","hero "+s.contour,h("span","tag","POWERGRAM / DEMO"),h("h1","",s.alias||tr("Ваше пространство","Your space")),row(h("span","pill",s.premium?"PowerNFT Premium (demo)":"PowerNFT"),s.emoji,h("span","pill",tr("Рейтинг","Rating")+" "+s.rating)),status?note(tr("NFT-статус: ","NFT status: ")+status.design.title+" #"+status.design.number):null,h("div","grid wallet",h("div","",note("DEMO STARS"),h("div","money",fmt(state.stars))),h("div","",note("DEMO GRAM"),h("div","money",fmt(state.gram)),note("≈ "+(state.gram*0.02).toFixed(2)+" USD (demo)"))),buttons(btn(tr("Обмен","Exchange"),exchange),btn(tr("История","History"),()=>go("history"),"ghost"))),
    panel(tr("Коллекция","Collection"),h("div","grid",h("div","item",h("div","money",state.items.length),note("NFT")),h("div","item",h("div","money",state.folders.length),note(tr("Папки","Folders")))),buttons(btn(tr("Конструктор NFT","NFT designer"),()=>native("catalog")),btn(tr("Мои NFT","My NFTs"),()=>go("items"),"ghost"))),
    panel(tr("Профили PowerNFT","PowerNFT profiles"),note(tr("Найдите коллекцию пользователя по Telegram ID.","Find a public collection by Telegram ID.")),btn(tr("Открыть профиль","Open profile"),findProfile)),
    panel(tr("Справка","Guide"),note(tr("1. Создайте дизайн в нативном редакторе. 2. Купите его за демо Stars. 3. Закрепите или передайте. 4. Включите публичный профиль для синхронизации. Никакие данные не меняют Telegram.","1. Create a design in the native editor. 2. Buy it with demo Stars. 3. Pin or transfer it. 4. Enable public profile for sharing. No Telegram data is changed.")),btn(tr("Диагностика","Diagnostics"),diagnostics,"ghost"))];
}
function exchange(){modal(tr("Обмен демо-валют","Demo exchange"),[select("currency",tr("Списать","Debit"),currencies(),"gram"),num("amount",tr("Количество (1 GRAM = 5 Stars)","Amount (1 GRAM = 5 Stars)"),5,1)],async(d,id)=>{await act("exchange",d,id);render()})}
function history(){return [title("История операций","Transaction history"),panel(tr("Последние 100 операций","Last 100 transactions"),state.ledger.length?state.ledger.map(l=>h("div","ledger",h("div","",h("strong","",l.kind),h("small","",date(l.created))),h("strong",l.delta>=0?"positive":"negative",(l.delta>0?"+":"")+fmt(l.delta)+" "+currency(l.currency)))):empty(tr("Нет операций","No transactions")))]}
function native(which,design){location.href="powernft://"+which+(design?"/"+encodeURIComponent(JSON.stringify(design)):"")}
function preview(d){return btn(tr("Анимация","Animation"),()=>native("preview",d),"ghost")}
function card(i,actions=[],extra=[]){
    const d=i.design;
    return h("article","item",h("div","item-head",h("div","gem","◆"),h("div","",h("h3","",d.title+" #"+d.number),note(d.model+" · "+d.backdrop+" · "+d.pattern))),row(h("span","pill","PowerNFT DEMO"),i.level!==undefined?h("span","pill","LVL "+i.level):null,i.pinned?h("span","pill","📌"):null,i.hidden?h("span","pill",tr("Скрыт","Hidden")):null,i.folder?h("span","pill",i.folder):null),extra,buttons(preview(d),actions));
}
function chooseDraft(label,op,params={},filter=()=>true){
    const available=drafts.filter(filter);
    if(!available.length){toast(tr("Создайте подходящий дизайн в конструкторе.","Create a matching design in the editor."));return}
    const opts=available.map((d,i)=>[String(i),d.title+" #"+d.number+" · "+d.model]);
    modal(label,[select("choice",tr("Дизайн","Design"),opts)],async(d,id)=>{await act(op,{...params,design:available[Number(d.choice)]},id);render()});
}
function itemActions(i){
    const listed=state.market.find(x=>x.id===i.id);
    return [
        btn(tr("Передать","Transfer"),()=>modal(tr("Передача NFT","Transfer NFT"),[num("target","Telegram ID",0,1,Number.MAX_SAFE_INTEGER)],async(d,id)=>{await act("gift",{item:i.id,target:validId(d.target)},id);render()}),"ghost"),
        btn(listed?tr("Снять","Unlist"):tr("Продать","Sell"),listed?confirmAction(tr("Снять с продажи?","Unlist?"),"unlist",{item:i.id}):()=>priceModal("list",i.id),"ghost"),
        btn(tr("Улучшить","Upgrade"),()=>chooseDraft(tr("Улучшить · 50 Stars","Upgrade · 50 Stars"),"upgrade",{item:i.id},d=>d.gift_id===i.design.gift_id),"ghost"),
        btn(tr("Крафт","Craft"),()=>craft(i),"ghost"),
        btn(tr("Настроить","Organize"),()=>organize(i),"ghost"),
        btn(tr("Статус","Status"),()=>modal(tr("Установить NFT-статус?","Set NFT status?"),[],async(_,id)=>{await act("settings",{settings:{...state.settings,status:i.id}},id);render()}),"ghost")
    ]
}
function craft(i){
    const matches=state.items.filter(x=>x.id!==i.id&&x.design.gift_id===i.design.gift_id);
    const ds=drafts.filter(x=>x.gift_id===i.design.gift_id);
    if(!matches.length||!ds.length){toast(tr("Нужны два NFT одной коллекции и новый дизайн.","Two NFTs of the same collection and a design required."));return}
    modal(tr("Крафт · два NFT + 75 Stars","Craft · two NFTs + 75 Stars"),[select("second",tr("Второй NFT","Second NFT"),matches.map(x=>[x.id,x.design.title+" #"+x.design.number])),select("d",tr("Новый дизайн","New design"),ds.map((x,j)=>[String(j),x.model+" #"+x.number]))],async(d,id)=>{await act("craft",{item:i.id,second:d.second,design:ds[Number(d.d)]},id);render()})
}
function organize(i){modal(tr("Коллекция и видимость","Collection & visibility"),[select("name",tr("Папка","Folder"),[["",tr("Без папки","No folder")],...state.folders.map(x=>[x,x])],i.folder),check("pinned",tr("Закрепить","Pin"),i.pinned),check("hidden",tr("Скрыть","Hide"),i.hidden)],async(d,id)=>{await act("organize",{item:i.id,...d},id);render()})}
function folderCreate(){modal(tr("Новая папка","New folder"),[field("name",tr("Название","Name"),"","text",48)],async(d,id)=>{await act("folder_create",d,id);render()})}
function items(){
    const list=state.items.filter(i=>!folder||i.folder===folder);
    const filter=h("select","");for(const [v,n] of [["",tr("Все NFT","All NFTs")],...state.folders.map(x=>[x,x])]){const o=h("option","",n);o.value=v;filter.append(o)}filter.value=folder;filter.onchange=()=>{folder=filter.value;render()};
    return [title("Коллекция NFT","NFT collection"),panel(tr("Конструктор и покупка","Designer & purchase"),note(tr("Оригинальные модели, фоны и узоры из Telegram. Номер и права на дизайн — только в PowerNFT.","Original Telegram models, backdrops and patterns. Preview numbers and ownership are PowerNFT-only.")),buttons(btn(tr("Каталог","Catalog"),()=>native("catalog")),btn(tr("По ссылке","By link"),()=>native("link"),"ghost")),btn(tr("Купить дизайн · 100 Stars","Buy design · 100 Stars"),()=>chooseDraft(tr("Купить дизайн · 100 Stars","Buy design · 100 Stars"),"mint")),note(tr("Дизайнов на устройстве: ","Device drafts: ")+drafts.length)),panel(tr("Папки","Folders"),filter,buttons(btn(tr("Создать","Create"),folderCreate,"ghost"),folder?btn(tr("Удалить папку","Delete folder"),()=>modal(tr("Удалить папку, сохранить NFT?","Delete folder, keep NFTs?"),[],async(_,id)=>{await act("folder_delete",{name:folder},id);folder="";render()}),"danger"):null)),h("div","cards",list.length?list.map(i=>card(i,itemActions(i))):empty(tr("Пока пусто","No items yet")))];
}
function priceModal(op,item){modal(op==="list"?tr("Выставить на продажу","Create listing"):tr("Предложить цену","Make offer"),[select("currency",tr("Демо-валюта","Demo currency"),currencies()),num("amount",tr("Цена","Price"),100,1)],async(d,id)=>{await act(op,{item,...d},id);render()})}
function market(){
    const listings=state.market;
    return [title("Маркетплейс","Marketplace"),note(tr("Сделки только с демо-активами PowerNFT. USD — условная оценка: 1 GRAM = 0,02 USD.","PowerNFT demo assets only. USD is simulated: 1 GRAM = 0.02 USD.")),panel(tr("Офферы","Offers"),state.offers.length?state.offers.map(o=>h("article","item",row(h("strong","",price(o.currency,o.amount)),h("span","pill",o.state)),note("#"+o.item.slice(0,8)+" · "+(o.buyer===uid?tr("От вас","Outgoing"):tr("Для вас","Incoming"))),o.state==="open"?buttons(...(o.seller===uid?[btn(tr("Принять","Accept"),confirmAction(tr("Принять оффер?","Accept offer?"),"accept",{offer:o.id})),btn(tr("Отклонить","Decline"),action("decline",{offer:o.id}),"ghost")]:[btn(tr("Отменить","Cancel"),action("cancel_offer",{offer:o.id}),"ghost")])):null)):empty(tr("Офферов нет","No offers"))),h("div","cards",listings.length?listings.map(i=>card(i,i.owner===uid?[btn(tr("Снять","Unlist"),action("unlist",{item:i.id}),"ghost")]:[btn(tr("Купить","Buy"),confirmAction(tr("Купить за ","Buy for ")+price(i.currency,i.amount)+"?","buy",{item:i.id,currency:i.currency,amount:i.amount})),btn(tr("Оффер","Offer"),()=>priceModal("offer",i.id),"ghost")],[h("strong","",price(i.currency,i.amount)),note(tr("Продавец: ","Seller: ")+i.owner)])):empty(tr("Нет предложений","No listings")))];
}
function findProfile(){modal(tr("Профиль PowerNFT","PowerNFT profile"),[num("target","Telegram ID",0,1,Number.MAX_SAFE_INTEGER)],async d=>{detail=await api("/v2/studio/profile/"+validId(d.target));page="profile";render()})}
function profilePage(){
    if(!detail)return [empty(tr("Профиль не найден","Profile unavailable"))];
    const s=detail.settings,person=detail.uid,status=detail.items.find(x=>x.id===s.status);
    return [btn(tr("Назад","Back"),()=>go("home"),"ghost"),h("section","hero "+s.contour,h("span","tag","POWERNFT DEMO PROFILE"),h("h1","",s.alias||("PowerNFT "+person)),row(s.premium?h("span","pill","Premium (demo)"):null,s.emoji,h("span","pill",tr("Рейтинг","Rating")+" "+s.rating)),status?h("p","",tr("NFT-статус: ","NFT status: ")+status.design.title+" #"+status.design.number):null,person!==uid?buttons(btn(tr("Подарить Premium · 250 Stars","Gift Premium · 250 Stars"),confirmAction(tr("Подарить демо Premium?","Gift demo Premium?"),"premium_gift",{target:person})),btn(tr("Сообщение","Message"),()=>messageModal(person),"ghost")):null),h("div","cards",detail.items.map(i=>card(i,i.owner!==uid?[btn(tr("Оффер","Offer"),()=>priceModal("offer",i.id),"ghost")]:[])))];
}
function settings(){
    const s=state.settings;
    const settingsForm=()=>modal(tr("Оформление профиля","Profile cosmetics"),[
        field("alias",tr("Псевдоним PowerNFT","PowerNFT alias"),s.alias,"text",40),field("display_username",tr("Локальный юзернейм (не Telegram)","Local username (not Telegram)"),s.display_username,"text",32),field("display_number",tr("Локальный номер","Local number"),s.display_number,"text",25),field("display_id",tr("Локальный ID","Local ID"),s.display_id,"text",20),check("premium","Premium (demo)",s.premium),field("emoji",tr("Эмодзи-статус","Emoji status"),s.emoji,"text",24),field("reaction",tr("Реакция","Reaction"),s.reaction,"text",24),num("rating",tr("Демо-рейтинг","Demo rating"),s.rating,0,9999),select("contour",tr("Контур","Contour"),[["none",tr("Нет","None")],["cyan","Cyan"],["gold","Gold"],["violet","Violet"]],s.contour),select("status",tr("NFT-статус","NFT status"),[["",tr("Нет","None")],...state.items.filter(x=>!x.hidden).map(x=>[x.id,x.design.title+" #"+x.design.number])],s.status),check("public",tr("Публичная коллекция PowerNFT","Public PowerNFT collection"),s.public),check("allow_messages",tr("Разрешить локальные сообщения","Allow local messages"),s.allow_messages)],async(d,id)=>{await act("settings",{settings:{...s,...d}},id);render()});
    const appearance=()=>modal(tr("Язык и тема","Language & theme"),[select("language",tr("Язык","Language"),[["ru","Русский"],["en","English"]],s.language),select("theme",tr("Тема","Theme"),themes(),s.theme)],async(d,id)=>{await act("settings",{settings:{...s,...d}},id);render()});
    return [title("Профиль и настройки","Profile & settings"),h("section","hero "+s.contour,h("span","tag","POWERNFT DEMO"),h("h1","",s.alias||"PowerNFT"),row(s.premium?"Premium (demo)":null,s.emoji,h("span","pill",tr("Рейтинг ","Rating ")+s.rating)),note(tr("Локальные данные (не Telegram):","Local data (not Telegram):")),h("p","","@"+(s.display_username||"—")+" · "+(s.display_number||"—")+" · ID "+(s.display_id||"—")),btn(tr("Изменить оформление","Edit cosmetics"),settingsForm)),panel(tr("Внешний вид","Appearance"),btn(tr("Язык и тема","Language & theme"),appearance,"ghost"),btn(tr("Скрыть NFT-статус","Clear NFT status"),confirmAction(tr("Убрать статус?","Clear status?"),"settings",{settings:{...s,status:""}}),"ghost")),panel(tr("Данные","Data"),note(tr("Импорт и сброс касаются оформления. Предметы и история сделок не удаляются.","Import/reset affects cosmetics only. Items and transaction history are preserved.")),buttons(btn(tr("Экспорт","Export"),()=>modal(tr("Скопировать JSON","Copy JSON"),[{key:"json",label:"JSON",type:"textarea",value:JSON.stringify({version:1,settings:s},null,2),readonly:true}],async()=>{}),"ghost"),btn(tr("Импорт","Import"),()=>modal(tr("Вставьте JSON оформления","Paste cosmetics JSON"),[{key:"json",label:"JSON",type:"textarea",max:12000}],async(d,id)=>{const o=JSON.parse(d.json);if(o.version!==1||!o.settings||typeof o.settings!=="object")throw Error("Invalid backup");const next={...s};for(const k of Object.keys(s))if(k!=="status"&&k!=="public"&&k!=="allow_messages"&&Object.hasOwn(o.settings,k))next[k]=o.settings[k];await act("settings",{settings:next},id);render()}),"ghost")),btn(tr("Сброс оформления","Reset cosmetics"),confirmAction(tr("Сбросить настройки?","Reset cosmetics?"),"reset_settings",{}),"danger"),btn(tr("Диагностика","Diagnostics"),diagnostics,"ghost"))];
}
async function diagnostics(){const r=await api("/v2/studio");modal(tr("Диагностика PowerNFT","PowerNFT diagnostics"),[{key:"report",label:tr("Отчёт без токена","Report without token"),type:"textarea",readonly:true,value:JSON.stringify({api:"v2",account_match:r.uid===uid,uid,items:r.items.length,local_drafts:drafts.length,ledger:r.ledger.length,kind:r.kind,theme:r.settings.theme},null,2)}],async()=>{})}
function channelForm(ch=null){
    const m=ch?.metrics||{},fields=[field("name",tr("Название канала","Channel title"),ch?.title||"","text",48),field("description",tr("Описание","Description"),ch?.description||"","text",280),select("theme",tr("Тема","Theme"),themes(),ch?.theme||"system"),check("public",tr("Публичный канал PowerNFT","Public PowerNFT channel"),ch?.public||false)];
    const defs=[["subscribers","Подписчики","Subscribers"],["views","Просмотры","Views"],["reactions","Реакции","Reactions"],["stars","Звёзды","Stars"],["boosts","Бусты","Boosts"],["gifts","Подарки","Gifts"],["growth_per_day","Рост в день","Daily growth"]];
    for(const [k,r,e] of defs)fields.push(num(k,tr(r,e)+" (demo)",m[k]||0,0,k==="growth_per_day"?1000000:1000000000));
    modal(ch?tr("Оформление канала","Channel settings"):tr("Создать демо-канал","Create demo channel"),fields,async(d,id)=>{const metrics={};for(const [k] of defs){metrics[k]=d[k];delete d[k]}await act(ch?"channel_edit":"channel_create",{...d,metrics,channel:ch?.id||""},id);await go("social")})
}
let socialChannels=[],inbox={messages:[],blocked:[]},adminData=null;
async function loadSocial(){socialChannels=(await api("/v2/studio/channels")).channels;if(page==="social")render()}
function social(){
    return [title("Социальное пространство","Social space"),panel(tr("Только PowerNFT","PowerNFT only"),note(tr("Показатели каналов — симуляция. Посты и комментарии доступны в отдельных каналах PowerNFT, а не в Telegram.","Channel metrics are simulated. Posts and comments exist in separate PowerNFT channels, not Telegram.")),buttons(btn(tr("Новый канал","New channel"),()=>channelForm()),btn(tr("Сообщения","Messages"),async()=>{inbox=await api("/v2/studio/messages");page="messages";render()},"ghost"))),panel(tr("Каналы","Channels"),socialChannels.length?socialChannels.map(ch=>h("article","item",h("strong","",ch.title),note(ch.description),note(fmt(ch.metrics.subscribers)+" "+tr("подписчиков (demo)","subscribers (demo)")),btn(tr("Открыть","Open"),()=>openChannel(ch.id),"ghost"))):empty(tr("Каналов пока нет","No channels yet")))];
}
async function openChannel(id){detail=await api("/v2/studio/channel/"+id);page="channel";render()}
function channelPage(){
    const ch=detail;if(!ch)return [empty("Channel not found")];const own=ch.owner===uid;
    return [btn(tr("Назад","Back"),()=>go("social"),"ghost"),h("section","hero",h("span","tag","POWERNFT DEMO CHANNEL"),h("h1","",ch.title),note(ch.description),h("div","grid",Object.entries(ch.metrics).map(([k,v])=>h("div","item",note(k+" · DEMO"),h("strong","",fmt(v))))),own?buttons(btn(tr("Оформление","Edit"),()=>channelForm(ch),"ghost"),btn(tr("Публикация","Post"),()=>modal(tr("Новая публикация","New post"),[{key:"body",label:tr("Текст","Text"),type:"textarea",max:2000}],async(d,id)=>{await act("post",{channel:ch.id,...d},id);await openChannel(ch.id)}))):null),panel(tr("Публикации","Posts"),ch.posts.length?ch.posts.map(p=>h("article","item",h("small","",date(p.created)+" · "+p.author),h("p","bodytext",p.body),p.comments.map(c=>h("div","item",h("small","",c.author+" · "+date(c.created)),h("p","bodytext",c.body))),btn(tr("Комментарий","Comment"),()=>modal(tr("Комментарий","Comment"),[{key:"body",label:tr("Текст","Text"),type:"textarea",max:2000}],async(d,id)=>{await act("comment",{post:p.id,...d},id);await openChannel(ch.id)}),"ghost"))):empty(tr("Нет публикаций","No posts")))];
}
function messageModal(target=0){modal(tr("Сообщение · 1 demo Star","Message · 1 demo Star"),[num("target","Telegram ID",target,1,Number.MAX_SAFE_INTEGER),{key:"body",label:tr("Текст","Text"),type:"textarea",max:2000}],async(d,id)=>{await act("message",{target:validId(d.target),body:d.body},id);inbox=await api("/v2/studio/messages");page="messages";render()})}
function messagesPage(){return [btn(tr("Назад","Back"),()=>go("social"),"ghost"),title("Локальные сообщения","Local messages"),note(tr("Сообщения PowerNFT хранятся на сервере и не являются секретными чатами Telegram. Получатель должен разрешить сообщения.","PowerNFT messages are stored on the server and are not Telegram secret chats. Recipients must opt in.")),buttons(btn(tr("Написать","Compose"),()=>messageModal()),btn(tr("Блокировка","Block"),()=>modal(tr("Заблокировать пользователя","Block user"),[num("target","Telegram ID",0,1,Number.MAX_SAFE_INTEGER)],async(d,id)=>{await act("block",{target:validId(d.target)},id);inbox=await api("/v2/studio/messages");render()}),"ghost")),panel(tr("Входящие и исходящие","Inbox & sent"),inbox.messages.length?inbox.messages.map(m=>h("article","item",h("small","",(m.sender===uid?tr("Кому: ","To: ")+m.recipient:tr("От: ","From: ")+m.sender)+" · "+date(m.created)),h("p","bodytext",m.body),btn(tr("Ответить","Reply"),()=>messageModal(m.sender===uid?m.recipient:m.sender),"ghost"))):empty(tr("Нет сообщений","No messages"))),panel(tr("Заблокированные","Blocked"),inbox.blocked.map(id=>row(String(id),btn(tr("Разблокировать","Unblock"),async()=>{await act("unblock",{target:id});inbox=await api("/v2/studio/messages");render()},"ghost"))))]}
async function loadAdmin(){adminData=await api("/v2/studio/admin");if(page==="admin")render()}
function admin(){
    if(!state.admin)return [empty("403")];
    const moderation=op=>modal(op==="ban"?tr("Блокировка PowerNFT","Suspend PowerNFT"):tr("Снять блокировку","Lift suspension"),[num("target","Telegram ID",0,1,Number.MAX_SAFE_INTEGER),field("body",tr("Причина","Reason"),"","text",280)],async(d,id)=>{await act(op,{...d,target:validId(d.target)},id);await loadAdmin()});
    const arrows=()=>modal(tr("Стрелки поддержки","Supporter arrows"),[num("id","Telegram ID",0,1,Number.MAX_SAFE_INTEGER),num("arrows",tr("Стрелки (0 — снять)","Arrows (0 — remove)"),1,0,100)],async d=>{validId(d.id);await api("/v1/admin/support","PUT",d)});
    return [title("Администрирование","Administration"),panel(tr("Модерация PowerNFT","PowerNFT moderation"),buttons(btn(tr("Бан","Ban"),()=>moderation("ban"),"danger"),btn(tr("Разбан","Unban"),()=>moderation("unban"),"ghost")),btn(tr("Выдать стрелки","Grant supporter arrows"),arrows)),panel(tr("Пользователи","Users"),adminData?adminData.users.map(u=>row(String(u.uid),h("span","pill",u.banned?tr("Заблокирован","Suspended"):tr("Активен","Active")))):empty(tr("Загрузка","Loading"))),panel(tr("Блокировки","Bans"),adminData?.bans.map(b=>h("article","item",h("strong","",String(b.uid)),note(b.reason),note(date(b.created))))||[])];
}
$("refresh").onclick=async()=>{try{await refresh();if(page==="social")await loadSocial();if(page==="admin")await loadAdmin();if(page==="channel"&&detail)await openChannel(detail.id);if(page==="messages"){inbox=await api("/v2/studio/messages");render()}toast(tr("Обновлено","Refreshed"))}catch(e){toast(e.message)}};
window.PowerNFTConnect=async(t,u,local,locale)=>{
    if(typeof t!=="string"||!Number.isSafeInteger(u)||u<=0)return;
    if(uid&&uid!==u){token="";state=null;location.reload();return}
    token=t;uid=u;lang=locale==="ru"?"ru":"en";drafts=Array.isArray(local)?local.slice(0,30):[];
    try{await refresh()}catch(e){$("main").replaceChildren(panel(tr("PowerNFT недоступен","PowerNFT unavailable"),note(e.message),btn(tr("Повторить","Retry"),()=>refresh())))}
};
window.PowerNFTDrafts=local=>{if(Array.isArray(local))drafts=local.slice(0,30);if(state)render()};
})();