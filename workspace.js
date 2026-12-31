Object.assign(EN,{
  'Управление':'Manage','Размер программы':'App size','Состояние':'Status','Открыть':'Open','Подробнее':'Details',
  'Доступные действия зависят от состояния файлов и настроек.':'Available actions depend on your files and settings.',
  'В корзину отправится вся папка {0}':'The entire folder {0} will be moved to the Recycle Bin.',
  'Сортировка':'Sort by','Перенесённые папки':'Moved folders',
'Обзор':'Overview','Проверить компьютер':'Check computer','Состояние компьютера':'Computer status','Последние действия':'Recent activity','Вся история':'All activity','История и откат':'History & undo','Очистить историю':'Clear history','Перенесённые папки':'Moved folders','Журнал операций':'Activity log','Хранилище':'Storage','Система':'System','Анализ дисков':'Disk usage','Программы':'Programs','Оформление':'Appearance','Тёмное':'Dark','Светлое':'Light','Мусор':'Junk','Остатки программ':'App leftovers','По дискам':'By drive','Список':'List','По размеру':'By size','Установленные':'Installed','Занята':'Running','Перенесена':'Moved','Перенос недоступен':'Cannot move','Нарушена связь':'Broken link','Нет записей':'No records','Проверить':'Check','Проверка…':'Checking…','Проверить снова':'Check again','Нет проверки':'Not checked','Временные файлы':'Temporary files','Проверь перед очисткой':'Review before cleaning','Удаление без восстановления':'Permanent removal','Открыть корзину':'Open Recycle Bin','Ссылки на папки':'Folder links','Не завершено':'Incomplete','Очистить кэш':'Clear cache','Кэш':'Cache','Профиль':'Profile','Локальные данные':'Local data','Данные программы':'App data','Возможное совпадение':'Possible match','Общий размер':'Total size','Показать пути':'Show paths','Групп':'Groups','Проверено':'Checked','Проверить версии':'Review versions','Работа в фоне':'Background activity','Запускать при входе в Windows':'Start when signing in to Windows','Оставлять в трее после закрытия':'Keep in tray after closing','Спрашивать перед отправкой в корзину':'Confirm moving files to Recycle Bin','Сменить тему':'Toggle theme','Применяю настройки для игр…':'Applying gaming settings…','Оптимизация и автоочистка памяти требуют фонового запуска, пока включены.':'Optimization and automatic memory cleanup require background startup while enabled.'});
const trUI=(ru,en)=>lang==='en'?en:ru;
let appMode='drives', versionReport=null, inspecting=false, overviewGen=0;
function themeSet(theme,save=true){
  document.documentElement.dataset.theme=theme;
  const dark=theme==='dark';
  $('theme').innerHTML='<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'+(dark?'<circle cx="12" cy="12" r="5.1"/><path d="M12 1.4v2.2M12 20.4v2.2M1.4 12h2.2M20.4 12h2.2M4.5 4.5l1.6 1.6m11.8 11.8 1.6 1.6M4.5 19.5l1.6-1.6M17.9 6.1l1.6-1.6" stroke="currentColor" stroke-width="1.85" stroke-linecap="round"/>':'<path d="M10.1 2.2c.53-.1.85.51.6.96a9.3 9.3 0 0 0 10.1 13.41c.55-.1.87.49.56.97A10.4 10.4 0 1 1 10.1 2.2Z"/>')+'</svg>';
  $('theme').title=dark?trUI('Включить светлую тему','Switch to light'):trUI('Включить тёмную тему','Switch to dark');
  $('theme').setAttribute('aria-label',$('theme').title);
  $('theme').onclick=()=>themeSet(theme==='dark'?'light':'dark');
  Array.from($('themes').children).forEach((b,i)=>b.setAttribute('aria-pressed',String(i===Number(theme==='light'))));
  if(save) { S.theme=theme; api().put('theme',theme); }
}
function buildRail(){
  const icons=[
    ['#bf8620','M3 11 12 3 21 11 M6 10V21H18V10M10 21V15H14V21'],
    ['#387bdc','M4 13H20L18 5H6ZM4 13V20H20V13M8 16H9'],
    ['#168e88','M5 19V12M12 19V5M19 19V9'],
    ['#6762cf','M4 4H10V10H4ZM14 4H20V10H14ZM4 14H10V20H4ZM14 14H20V20H14Z'],
    ['#6762cf','M4 12H20'],['#ce623d','M14 3 5 14H11L10 21 19 10H13Z'],
    ['#328e66','M3 7H21V17H3ZM7 10V13M12 10V13M17 10V13M7 17V20M12 17V20M17 17V20'],
    ['#427ba7','M5 5H19V19H5ZM9 9H15V15H9ZM9 2V5M15 2V5M9 19V22M15 19V22M2 9H5M19 9H22M2 15H5M19 15H22'],
    ['#9360ba','M4 11A8 8 0 1 1 6 18M3 5V11H9M12 8V13L16 15'],
    ['#737780','M3 7H9M15 7H21M3 17H5M11 17H21M9 4H15V10H9ZM5 14H11V20H5Z']];
  document.querySelectorAll('.cell').forEach((b,i)=>{
    const [color,path]=icons[i];
    b.insertAdjacentHTML('afterbegin','<svg style="background:'+color+'" viewBox="0 0 24 24"><path d="'+path+'" stroke="white" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>');
  });
}
function visit(id){
  document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==id);
  document.querySelectorAll('.cell').forEach(c=>c.setAttribute('aria-current',c.dataset.view===(id==='s6'?'s7':id)?'page':'false'));
  if(['home','history','s8'].includes(id)) refreshOverview();
  if(id==='s8')gpuPanel();
  if(id==='s3')poll();
  if(id==='s5'&&!mInfo&&$('mScan').hidden) mHome();
  if(id==='s2'&&!sizes.length) scan();
  if(id==='s6'||id==='s7'){
    const active=id==='s6'?'registered':appMode;
    document.querySelectorAll('.appTabs').forEach(box=>box.replaceChildren(...['drives','list','registered'].map((m,i)=>{
      const b=cleanButton(['По дискам','Список','Установленные'][i],()=>{if(m!=='registered') appMode=m; visit(m==='registered'?'s6':'s7')});
      b.className=m===active?'chosen':'';return b;
    })));
    if(id==='s6'&&!mv.started)mvScan();
    if(id==='s7'){
      $('mvTable').hidden=appMode==='drives'; $('mvBoard').hidden=!$('mvTable').hidden;
      document.querySelector('#s7 .sortBtn').hidden=appMode==='drives'; $('boardTools').hidden=appMode!=='drives';
      if(!mv.started) mvScan(); else mvRender();
    }
  }
}
function line(name,detail,action,fn){
  const r=el('div','entryRow'), body=el('div');
  body.append(el('b','',name)); if(detail) body.append(el('small','',detail));r.append(body);
  if(action) r.append(cleanButton(action,fn)); return r;
}
const localTime=stamp=>new Date(stamp*1000).toLocaleString(lang,{dateStyle:'short',timeStyle:'short'});
function logRow(r){
  const names={move:'Перенести',check:'Проверить',cleanup:'Очистка диска',cache:'Кэш',optimization:'Оптимизация',ram:'Память',recycle:'Корзина',erase:'Удалить',versions:'Старые версии',package:'Приложения Windows',leftovers:'Остатки программ',uninstall:'Удаление программ',drivers:'Драйверы',driverInstall:'Установка драйверов',driverClean:'Очистка драйверов'};
  const title=[r.kind==='move'?trUI('Перенос','Move'):t(names[r.kind]||r.kind),r.name,r.enabled===undefined?'':t(r.enabled?'включена':'выключена'),r.size!=null?fmt(r.size):'',r.partial?t('Не завершено'):''].filter(Boolean).join(' · ');
  const row=line(title,localTime(r.time),...(r.kind==='recycle'?['Открыть корзину',()=>api().open_bin()]:r.kind==='optimization'&&r.enabled&&S.applied?['Отключить',()=>visit('s1')]:[]));
  const parts=[r.error,r.path,...(r.names||[]),...(r.changes||[]).map(pair=>pair.join(' → ')),r.backup].filter(Boolean);
  if(['cleanup','erase','cache','driverClean'].includes(r.kind))row.firstChild.lastChild.append(' · '+trUI('Без отката','Cannot undo'));
  if(parts.length)row.firstChild.append(disclosure(t('Подробнее'),parts));
  return row;
}
function disclosure(title,parts){
  const d=el('details');d.append(el('summary','',title),...parts.map(p=>el('small','pathText',p)));return d;
}
async function refreshOverview(){
  const gen=++overviewGen;
  try{
    const {history,links,drives}=await api().overview();
    if(gen!==overviewGen)return;
    $('homeDisks').replaceChildren(...drives.map(d=>{
      const b=el('button','surface diskSummary'),bar=el('div','cap'+(d.free<d.total*.1?' low':'')),f=el('i');
      f.style.width=(100-100*d.free/d.total)+'%'; bar.append(f);
      b.innerHTML=diskSvg(d);b.append(el('b','',d.letter+(d.hdd==null?'':'  ·  '+(d.hdd?'HDD':'SSD'))),bar,el('small','',t('свободно {0} из {1}',fmt(d.free),fmt(d.total))));
      b.onclick=()=>{visit('s5');mStart(d.root,d.total-d.free)};return b;
    }));
    const drv=history.find(r=>r.kind==='drivers'),unknown=trUI('Пока не проверяли','Not checked yet'),bad=links.filter(l=>!l.ok).length;
    $('lastDrv').textContent=drv?trUI('Последняя проверка ','Last checked ')+localTime(drv.time)+' · '+trUI('Обновлений ','Updates ')+drv.count:unknown;
    $('homeChecks').replaceChildren(
      line(t('Очистка диска'),scanning?t('Считаю…'):sizes.length?$('diskTotal').textContent:unknown,'Открыть',()=>visit('s2')),
      line(t('Старые версии'),versionReport?t('Групп')+' · '+versionReport.groups.length:inspecting?t('Проверка…'):unknown,'Проверить версии',()=>{visit('s2');versionReport?renderOld(versionReport):oldVersions()}),
      line(t('Ссылки на папки'),links.length?(bad?trUI('Требуют проверки — ','Review needed — ')+bad:trUI('Проверено — ','Checked — ')+links.length):trUI('Нет перенесённых папок','No folders moved'),'История и откат',()=>visit('history')),
      line(t('Драйверы'),$('lastDrv').textContent,'Открыть',()=>visit('s8')));
    $('movesLog').replaceChildren(...links.map(l=>line(t(l.ok?l.profile?'Данные программы':'Перенесена':'Нарушена связь'),l.home+' → '+l.path,l.ok?(l.profile?'Программы':'Вернуть'):'Подробнее',()=>returnLink(l))));
    for(const [id,n] of [['journal',200],['recent',3]])$(id).replaceChildren(...history.slice(0,n).map(logRow));
    for(const id of ['journal','recent','movesLog'])if(!$(id).childElementCount)$(id).append(line(t('Нет записей')));
  }catch(e){status(t('Ошибка: ')+e)}
}
async function returnLink(l){
  if(!l.ok)return cleanupDialog('Нарушена связь',l.home+' → '+l.path);
  appMode='drives';visit('s7');if(l.profile)return;
  while(mv.running&&!$('s7').hidden&&!mv.apps.some(a=>a.path===l.path))await sleep(250);
  if($('s7').hidden)return;
  const a=mv.apps.find(a=>a.path===l.path);
  if(a)mvAsk(a,l.home.slice(0,2));else cleanupDialog('Перенос недоступен',l.path);
}
async function inspectPC(){
  if(inspecting||busy||scanning)return;
  const options=await chooseDrives();if(!options)return;
  inspecting=true;versionReport=null;$('inspectPC').textContent=t('Остановить');
  $('inspectPC').onclick=()=>api().versions_stop();
  try{
    const disk=scan(); refreshOverview();await api().versions_start(options.letters,options.full);
    for(;;){const s=await api().versions_status();if(s.error)throw Error(s.error);if(!s.busy){if(!s.cancel)versionReport=s;break}await sleep(400)}
    await disk;
  }catch(e){status(t('Ошибка: ')+e)}
  finally{inspecting=false;$('inspectPC').textContent=t('Проверить компьютер');$('inspectPC').onclick=inspectPC;refreshOverview()}
}
function eraseJournal(){
  if(confirm(trUI('Стереть журнал? Перенесённые папки и резервные копии останутся.','Clear history? Moved folders and backups will remain.')))api().history_clear().then(refreshOverview);
}

function stateTag(a){
  const state={locked:'Перенос недоступен',busy:'Занята',broken:'Нарушена связь',moved:'Перенесена'}[a.availability];
  return el('small','state '+a.availability,state?t(state):'');
}
function groupedTiles(rows){
  const groups=new Map();
  for(const a of rows){
    const key=a.family||a.id;
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(a);
  }
  return [...groups.values()].map(group=>{
    if(group.length===1)return mvTile(group[0]);
    const d=el('details','family'),head=el('summary','',group[0].name+' × '+group.length+' · '+fmt(group.reduce((sum,a)=>sum+(a.size||0),0)));
    d.append(head,cleanButton('Проверить версии',()=>{visit('s2');oldVersions()}));
    for(const a of group){
      const tile=mvTile(a);tile.querySelector('b').textContent=[a.name,a.version].filter(Boolean).join(' ');d.append(tile);
    }
    return d;
  });
}
function drawApps(){
  const q=$('mvQuery').value.toLowerCase().trim();
  const rows=releaseRows(mv.apps.filter(a=>boardMatch(a,q)));
  rows.sort(sortBy(mv.sort,mv.rev));
  $('mvTable').replaceChildren(...rows.map(a=>{
    const row=el('button','appLine');const title=el('span','',a.name+' '+(a.version||''));
    title.append(el('small','',a.path));
    row.append(mvIcon(a),title,stateTag(a),el('b','',a.size==null?'…':fmt(a.size)));
    row.onclick=()=>mvInfo(a);return row;
  }));
  if(!rows.length&&!mv.running)$('mvTable').append(line(t('Нет записей')));
}
function openRegistered(a){
  const match=mv.apps.find(x=>x.reg===a.id);
  if(match)return mvInfo(match);
  appSel=a.id;appRender();
  const box=cleanupDialog(a.name,[a.publisher,a.version,a.path].filter(Boolean).join(' · '));
  box.append(cleanButton('Остатки программ',appLeftovers),cleanButton('Начать удаление',appRemove));
}
async function showStorage(a,box){
  try{
    const r=await api().app_storage(a.id);
    if(infoFor!==a.id)return;
    box.className='about';box.replaceChildren(line(t('Общий размер'),fmt(r.total)),stateTag({availability:r.state}));
    for(const i of r.data)box.append(disclosure(t(i.known?'Данные программы':'Возможное совпадение')+' · '+fmt(i.size),[i.original,i.path].filter((p,j)=>!j||p!==i.original)));
    const recent=r.history||[];
    if(recent.length)box.append(disclosure(t('Последние действия'),recent.map(h=>localTime(h.time)+' · '+t(({move:'Перенести',cache:'Кэш',check:'Проверить'})[h.kind]||h.kind))));
    if(r.cache!=null){
      const b=cleanButton('Очистить кэш',async()=>{
        if(!confirm(t('Очистить кэш')+' · '+a.name+' · '+fmt(r.cache)+'?'))return;
        b.disabled=true;
        try{
          const result=await api().app_cache_clear(a.id);
          if(infoFor!==a.id)return;
          if(result.error)throw Error(result.error);
          await showStorage(a,box);if(infoFor===a.id)box.append(el('small','',t('освобождено ')+fmt(result.size)+' · '+t('Пропущено — {0}',result.skipped)));
          sizes=[];
        }catch(e){if(infoFor===a.id)box.append(el('small','',String(e)))}finally{b.disabled=false}
      });
      b.disabled=!r.cache||!['ready','moved'].includes(r.state);
      box.append(disclosure(trUI('Кэш текущего пользователя','Current user cache')+' · '+fmt(r.cache),r.cachePaths),b);
    }
  }catch(e){if(infoFor===a.id){box.className='about';box.textContent=String(e)}}
}
function reviewLeftovers(){
  const box=cleanupDialog('Остатки программ',trUI('Выбери программу для проверки. Установленные приложения могут использовать эти файлы.','Select an app. Installed apps may still need these files.'));
  const input=el('input');input.type='search';input.placeholder=t('Найти программу');
  const list=el('div');
  input.oninput=()=>list.replaceChildren(...apps.filter(a=>a.name.toLowerCase().includes(input.value.toLowerCase())).map(a=>line(a.name,a.version,'Проверить',()=>{appSel=a.id;appLeftovers()})));
  box.append(cleanButton('Остатки Adobe',adobeLeftovers),input,list);input.oninput();input.focus();
}
function folderName(p){
  const kind=/\\cache/i.test(p)?'Кэш':/\\Roaming\\/i.test(p)?'Профиль':/\\Local(Low)?\\/i.test(p)?'Локальные данные':'Данные программы';
  return t(kind)+' · '+p.split('\\').pop();
}
function cleanSize(c,i){
  if(!c.on)return 0;
  if(c.picks&&c.details)return c.details.reduce((n,x,k)=>n+(c.picks.has(k)?Math.max(0,x.size):0),0);
  return Math.max(0,sizes[i]||0);
}
function renderCleanup(){
  const box=$('cats'),top=box.scrollTop;box.replaceChildren();
  const labels=[trUI('Кэш и временные файлы','Cache and temporary files'),'Проверь перед очисткой','Удаление без восстановления'];
  for(const [risk,title] of labels.entries()){
    if(!S.cats.some(c=>c.risk===risk))continue;
    box.append(el('h3','risk'+risk,t(title)));
    S.cats.forEach((c,i)=>{
      if(c.risk!==risk)return;
      const save=()=>{
        api().put('cats',Object.fromEntries(S.cats.map(x=>[x.name,x.on&&!x.picks&&x.risk!==2])));
        renderCleanup();
      };
      const row=toggleRow(t(c.name),[tag(sizes[i]==null?'…':sizes[i]<0?'?':fmt(c.picks?cleanSize(c,i):sizes[i]))],c.on,()=>{c.on=!c.on;c.picks=null;save()});
      row.querySelector('.name').append(el('small','',t(c.note)));
      if(c.picks&&c.picks.size)row.setAttribute('aria-checked','mixed');
      const group=el('div','cleanGroup');group.append(row);box.append(group);
      if(c.parts>1){
        const expand=cleanButton(c.open?'−':'+',()=>{c.open=!c.open;renderCleanup()});
        expand.setAttribute('aria-expanded',c.open?'true':'false');expand.title=t('Подробнее')+' · '+t(c.name);group.append(expand);
        if(c.open){
          if(!c.details){
            box.append(el('small','',c.err||t('Считаю…')));
            if(!c.pending&&!c.err){
              const promise=api().category_info(i);c.pending=promise;
              promise.then(items=>{if(c.pending===promise)c.details=items}).catch(e=>c.err=String(e)).finally(()=>{if(c.pending===promise){c.pending=null;renderCleanup()}});
            }
          }else c.details.forEach((x,j)=>{
            const child=toggleRow(x.name,[tag(fmt(x.size))],c.picks?c.picks.has(j):c.on,()=>{
              if(!c.picks)c.picks=new Set(c.on?c.details.map((_,k)=>k):[]);
              if(c.picks.has(j))c.picks.delete(j);else c.picks.add(j);
              c.on=!!c.picks.size;if(!c.on||c.picks.size===c.parts)c.picks=null;save();
            });child.classList.add('child');box.append(child);
          });
        }
      }
    });
  }
  box.scrollTop=top;
  const total=S.cats.reduce((s,c,i)=>s+cleanSize(c,i),0),unknown=S.cats.some((c,i)=>c.on&&sizes[i]<0);
  $('diskTotal').textContent=scanning?t('Считаю…'):t('Можно освободить ')+fmt(total)+(unknown?t(' и ещё остатки обновлений'):'');
  $('tShell').textContent=scanning?'…':sizes.length?fmt(total):'';
  $('diskBtn').querySelector('.label').textContent=t('Очистить')+(total?' '+fmt(total):'');
  $('diskBtn').disabled=busy||scanning||(!total&&!unknown)||S.cats.some(c=>c.picks&&!c.details);
  document.querySelector('#s2 .ibtn').disabled=busy||scanning;
  $('diskBtn').classList.add('accent');
}
function cleanDisk(){
  const selection={},names=[];
  S.cats.forEach((c,i)=>{
    if(!c.on)return;
    selection[i]=c.picks?[...c.picks]:'all';
    names.push(t(c.name)+(c.picks?' · '+[...c.picks].map(j=>c.details[j].name).join(', '):'')+' · '+(sizes[i]<0?'?':fmt(cleanSize(c,i))));
  });
  const box=cleanupDialog('Удаление без восстановления',$('diskTotal').textContent);
  for(const name of names)box.append(line(name));
  const ok=el('button','act danger',t('Очистить'));
  ok.onclick=()=>{
    $('modal').hidden=true;
    peelTask($('diskBtn'),t('Очищаю диск'),async()=>{
      progNote=diskReport(await api().clean_disk(selection,true));
      S.cats.forEach(c=>{if(c.risk===2){c.on=false;c.picks=null}});
      resetParts();sizes=await api().scan();
    });
  };
  $('mBtns').prepend(ok);$('mBtns').lastChild.focus();
}
function resetParts(){S.cats.forEach(c=>{c.details=null;c.pending=null;c.err='';if(c.picks)c.open=true})}


function volumeName(d){
  const name=(d.label||'').trim();
  return /^(новый том|new volume|локальный диск|local disk)$/i.test(name)?'':name;
}
function fillSelect(id,items){
  const s=$(id),current=s.value;
  s.replaceChildren(...items.map(([v,txt])=>new Option(txt,v)));
  if(items.some(([v])=>v===current))s.value=current;
}
function setupBoard(){
  mv.sort=Object.hasOwn(SORTS,S.board_sort)?S.board_sort:'size';
  mv.rev=!!S.board_reverse;
  const refresh=()=>{
    $('boardDirection').textContent=t(SORTS[mv.sort][Number(mv.rev)+1])+'  '+((mv.sort==='size')!==mv.rev?'↓':'↑');
    $('boardOrder').value=mv.sort;syncChoice($('boardOrder'));
  };
  fillSelect('boardOrder',Object.entries(SORTS).map(([v,labels])=>[v,t(labels[0])]));
  $('boardOrder').onchange=e=>{mv.sort=S.board_sort=e.target.value;mv.rev=S.board_reverse=false;api().put('board_sort',mv.sort);api().put('board_reverse',false);refresh();mvRender()};
  $('boardDirection').onclick=()=>{mv.rev=S.board_reverse=!mv.rev;api().put('board_reverse',mv.rev);refresh();mvRender()};

  refresh();
}
function boardMatch(a,q){
  return !q||[a.name,a.path,a.publisher,a.version,a.family].join(' ').toLowerCase().includes(q);
}
async function chooseDrives(){
  if(inspecting){cleanupDialog('Старые версии',trUI('Проверка уже запущена в обзоре.','Overview scan in progress.'));return null}
  const box=cleanupDialog('Старые версии',trUI('Где искать старые версии? Сравниваются только выбранные диски.','Select drives to scan. Only selected drives are compared.'));
  const cancel=$('mBtns').lastChild;
  let drives;
  try{drives=(await api().mv_drives()).filter(d=>['NTFS','REFS'].includes(d.fs.toUpperCase()))}
  catch(e){$('mText').textContent=String(e);return null}
  if(!cancel.isConnected||$('modal').hidden)return null;
  const selected=new Set(drives.filter(d=>S.version_drives?.length?S.version_drives.includes(d.letter):d.hdd===false||d.system).map(d=>d.letter));
  const go=el('button','act accent wide',trUI('Начать проверку','Start scan'));
  go.id='beginVersions';go.disabled=!selected.size;
  for(const d of drives){
    const [row,input]=cleanChoice([d.letter,volumeName(d),d.hdd==null?'':d.hdd?'HDD':'SSD',fmt(d.total)].filter(Boolean).join('  ·  '));
    input.checked=selected.has(d.letter);input.value=d.letter;
    input.onchange=()=>{if(input.checked)selected.add(d.letter);else selected.delete(d.letter);go.disabled=!selected.size};
    box.append(row);
  }
  const [force,full]=cleanChoice(trUI('Перечитать версии всех программ без кэша','Read all version data without cache'));
  box.append(force,el('small','',trUI('HDD обычно проверяется дольше. Папки проверяются заново, сведения о неизменённых программах берутся из кэша.','Scanning an HDD may take longer. Folders are checked again. Unchanged files reuse cached version data.')));
  $('mBtns').prepend(go);
  return new Promise(resolve=>{
    cancel.onclick=()=>{$('modal').hidden=true;resolve(null)};
    go.onclick=()=>{
      if(!selected.size)return;
      S.version_drives=[...selected];api().put('version_drives',S.version_drives);
      $('modal').hidden=true;resolve({letters:S.version_drives,full:full.checked});
    };
  });
}
let gpuRequest=0;
function gpuButton(label,action){
  const b=el('button','act',label);b.onclick=action;return b;
}
function startNvidia(item){
  if(busy)return;
  const title='NVIDIA '+item.branch+' '+item.version;
  modal(title,trUI('Скачать драйвер с сайта NVIDIA, проверить цифровую подпись и открыть мастер установки? Сохрани работу. Во время установки экран может погаснуть.','Download the driver from NVIDIA, check its digital signature and launch setup? Save your work. The display may go blank during installation.')+' '+(item.size||''),[]);
  const start=gpuButton(trUI('Скачать и запустить','Download and run'),async()=>{
    $('modal').hidden=true;
    await task(title,async()=>{
      try{
        const r=await api().gpu_install(item.id);
        progNote=r.verified?trUI('Установлено ','Installed ')+item.version:trUI('Смена версии не подтверждена. Код установщика ','Driver change not confirmed. Setup exit code ')+r.code;
        $('drvResult').textContent=progNote;
      }catch(e){$('drvResult').textContent=String(e);throw e}
    });
    gpuPanel();
  });
  start.classList.add('accent');
  $('mBtns').replaceChildren(start,closeBtn());$('mBtns').lastChild.focus();
}
function pressNote(v,articles){
  const adverse=(articles||[]).filter(a=>a.warning);
  const title=articles==null?trUI('Не удалось получить публикации','News unavailable'):
    adverse.length>=2?trUI('Если всё стабильно, лучше подождать','Consider waiting if your system is stable'):
    adverse.length?trUI('Есть жалобы, данных для вывода мало','Some concerns, limited evidence'):
    trUI('Недостаточно данных для рекомендации','Insufficient evidence for a recommendation');
  const box=el('details','press'),summary=el('summary','',v+' · '+title);
  if(adverse.length>=2)summary.className='caution';
  box.append(summary);
  box.append(el('small','',trUI('Англоязычные заголовки из Google Новостей. Публикаций с упоминанием проблем — ','English headlines via Google News. Reports mentioning issues — ')+adverse.length+' / '+(articles||[]).length+'. '+trUI('Издания могут ссылаться на один случай. Это не тест видеокарты.','Sources may cover the same event. This is not a GPU test.')));
  for(const a of articles||[]){
    const b=cleanButton(a.title+' ↗',()=>api().gpu_open(a.link));b.title=a.source;box.append(b);
  }
  return box;
}
async function gpuPanel(refresh=false){
  const g=$('gpu'),seq=++gpuRequest;
  g.hidden=false;g.replaceChildren(line('NVIDIA',t('Проверяю…')));
  try{
    const data=await api().nvidia();
    if(seq!==gpuRequest)return;
    g.replaceChildren();g.hidden=!data.cards.length;
    if(!data.cards.length)return;
    const fallback=()=>api().gpu_open('https://www.nvidia.com/en-us/geforce/drivers/');
    for(const card of data.cards){
      const v=card.version;
      const row=line(card.name+' · '+v,trUI('Установленный драйвер','Installed driver'));
      const select=el('select');select.setAttribute('aria-label',trUI('Оценка драйвера','Rate driver'));
      select.add(new Option(trUI('Моя оценка','My rating'),''));
      select.add(new Option(trUI('Стабильно','Stable'),'stable'));
      select.add(new Option(trUI('Есть фризы','Stutters'),'stutter'));
      select.value=data.notes[v]||'';
      select.onchange=async()=>{select.disabled=true;try{data.notes=await api().gpu_note(v,select.value)}catch(e){status(String(e))}finally{select.disabled=false}};
      row.append(select);g.append(row);
    }
    const bar=el('div','gpuTools'),reload=cleanButton(trUI('Обновить каталог','Refresh catalog'),()=>gpuPanel(true));
    reload.disabled=true;
    bar.append(el('small','',trUI('Проверяю NVIDIA и публикации…','Checking NVIDIA and news…')),reload,cleanButton('NVIDIA ↗',fallback));g.append(bar);
    let list;
    try{list=await api().gpu_catalog(refresh)}catch(e){list=[]}
    if(seq!==gpuRequest)return;
    reload.disabled=false;
    const stamp=list.find(c=>c.stamp)?.stamp;
    bar.firstChild.textContent=stamp?trUI('Проверено ','Checked ')+localTime(stamp):trUI('Каталог недоступен. Проверь на сайте NVIDIA.','Catalog unavailable. Check NVIDIA online.');
    for(const card of data.cards){
      const entry=list.find(row=>row.name===card.name);
      if(!entry)continue;
      const newer=entry.choices.filter(d=>Number(d.version)>Number(card.version));
      if(!newer.length&&entry.choices.length)g.append(line(trUI('В каталоге NVIDIA нет более новой версии','No newer version in the NVIDIA catalog')));
      for(const d of newer){
        const row=line(d.branch+' '+d.version,d.size||'');
        const go=gpuButton(d.ready?trUI('Обновить','Update'):trUI('На сайте NVIDIA ↗','NVIDIA website ↗'),()=>d.ready?startNvidia(d):api().gpu_open(d.page));
        go.classList.add('driverUpdate');go.disabled=busy;
        row.append(go);g.append(row);
      }
      for(const v of [...new Set([...newer.map(d=>d.version),card.version])])g.append(pressNote(v,entry.reports[v]));
    }
    g.append(el('small','',data.resets==null?trUI('Журнал Windows недоступен.','Windows log unavailable.'):trUI('Сбросы NVIDIA за 7 дней — ','NVIDIA resets over 7 days — ')+data.resets+trUI('. Это не счётчик микрофризов.','. This does not measure microstutters.')));
  }catch(e){if(seq===gpuRequest)g.replaceChildren(line('NVIDIA',String(e)))}
}

function releaseRows(rows){
  const seen=new Map();
  for(const a of rows){
    const id=a.release&&a.version&&!a.reg&&!a.home?[a.release,a.family,a.version.replace(/(\.\d+\.\d+)\.0$/,'$1'),a.publisher].join('|'):a.id;
    if(!seen.has(id)){seen.set(id,a);continue}
    const first=seen.get(id);
    const primary=a.path.toLowerCase().includes('\\app\\')?a:first;
    seen.set(id,{...primary,copies:[...(first.copies||[first.path]),a.path]});
  }
  return [...seen.values()];
}

// The select retains the value and change handler. A single popover is shared by all fields.
const picker=el('div','choiceMenu');
picker.id='choiceMenu';picker.hidden=true;picker.setAttribute('role','listbox');document.body.append(picker);
let owner=null;
function hideChoices(focus=false){
  if(!owner)return;
  owner.ui.setAttribute('aria-expanded','false');
  if(focus)owner.ui.focus();
  owner=null;picker.hidden=true;
}
function syncChoice(s){
  if(!s.isConnected)return;
  if(!s.ui){
    const b=s.ui=el('button','choiceTrigger');b.type='button';
    b.setAttribute('aria-haspopup','listbox');b.setAttribute('aria-controls',picker.id);b.setAttribute('aria-expanded','false');
    s.classList.add('nativeChoice');s.tabIndex=-1;s.after(b);
    b.onclick=e=>{e.preventDefault();owner===s?hideChoices():showChoices(s)};
    b.onkeydown=e=>{if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();showChoices(s)}};
    s.addEventListener('change',()=>syncChoice(s));
  }
  const b=s.ui;
  b.textContent=s.selectedOptions[0]?.text||'—';
  b.title=b.textContent;
  b.disabled=s.disabled||!s.options.length;
  b.setAttribute('aria-label',[(s.getAttribute('aria-label')||s.parentNode.firstChild?.nodeValue||'').trim(),b.textContent].filter(Boolean).join(' · '));
}
function showChoices(s){
  hideChoices();owner=s;
  s.ui.setAttribute('aria-expanded','true');
  picker.replaceChildren(...Array.from(s.options,(o,i)=>{
    const b=el('button','',o.text);b.type='button';b.disabled=o.disabled;
    b.setAttribute('role','option');b.setAttribute('aria-selected',String(o.selected));
    b.onclick=()=>{hideChoices(true);if(s.selectedIndex===i)return;s.selectedIndex=i;s.dispatchEvent(new Event('change',{bubbles:true}));syncChoice(s)};
    return b;
  }));
  const r=s.ui.getBoundingClientRect();
  picker.style.minWidth=Math.min(innerWidth-24,Math.max(164,r.width))+'px';
  picker.style.maxHeight=Math.max(100,Math.max(r.top,innerHeight-r.bottom)-22)+'px';
  picker.hidden=false;
  picker.style.left=Math.max(10,Math.min(innerWidth-picker.offsetWidth-12,r.left))+'px';
  picker.style.top=(r.bottom+picker.offsetHeight+12<innerHeight?r.bottom+6:Math.max(8,r.top-picker.offsetHeight-6))+'px';
  picker.children[s.selectedIndex]?.focus({preventScroll:true});
}
picker.onkeydown=e=>{
  const opts=Array.from(picker.children).filter(o=>!o.disabled);
  const i=opts.indexOf(document.activeElement);
  if(['Escape','Tab'].includes(e.key)){hideChoices(true);return}
  if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
    e.preventDefault();opts[e.key==='Home'?0:e.key==='End'?opts.length-1:(i+(e.key==='ArrowDown'?1:-1)+opts.length)%opts.length]?.focus()
  }
};
document.addEventListener('pointerdown',e=>{if(owner&&!owner.ui.contains(e.target)&&!picker.contains(e.target))hideChoices()},true);
document.addEventListener('scroll',e=>{if(!picker.contains(e.target))hideChoices()},true);
window.addEventListener('resize',()=>hideChoices());
window.addEventListener('blur',()=>hideChoices());
new MutationObserver(records=>{
  for(const r of records){
    if(r.target.tagName==='SELECT')syncChoice(r.target);
    for(const n of r.addedNodes)if(n.nodeType===1){
      if(n.tagName==='SELECT')syncChoice(n);else n.querySelectorAll('select').forEach(syncChoice);
    }
  }
  if(owner&&!owner.isConnected)hideChoices();
}).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','aria-label']});
document.querySelectorAll('select').forEach(syncChoice);
