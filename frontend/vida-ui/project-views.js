// Exact saved XYZ geometry and imported coordinates; no illustrative layout.
export function renderLoads(data,{t,esc}) {
 if(!data?.total)return `<p class="muted">${t('No saved load list.','فهرست بار ثبت نشده است.')}</p>`;
 const value=v=>v==null?'—':esc(String(v));
 const rows=data.rows.map(r=>`<tr><td>${value(r.row)}</td><td>${value(r.device || r.profile || r.group)}${r.warning?'<br>'+t('Check schedule/hours consistency','تطابق ساعت کار و مدت بررسی شود'):''}</td><td>${value(r.count)}</td><td>${value(r.watts)}</td><td>${value(r.phase)}</td><td>${r.schedule_status==='CLOCK_TIMES_UNKNOWN'?t('Exact times unknown','زمان دقیق نامشخص'):value(r.start)+'–'+value(r.end)}</td><td>${value(r.hours)}</td><td>${value(r.daily_energy_kwh)}</td><td>${value(r.day_energy_kwh)}</td><td>${value(r.night_energy_kwh)}</td></tr>`).join('');
 return `<details open><summary>${t('Saved load consumption','مصارف بارهای ثبت‌شده')} (${value(data.total)})</summary><div class="table-scroll" style="max-width:100%;overflow:auto"><table><thead><tr>${[t('Row','ردیف'),t('Device','دستگاه'),t('Count','تعداد'),'W',t('Phase','فاز'),t('Schedule','ساعت کار'),'h/day','kWh/day',t('Day kWh','روز kWh'),t('Night kWh','شب kWh')].map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>
 ${data.energy_needs_review?`<p role="status">${t('Schedule and hours disagree in rows', 'ساعت شروع/پایان و مدت ثبت‌شده در این ردیف‌ها هم‌خوان نیستند')}: ${data.inconsistent_schedule_rows.map(value).join('، ')}. ${t('Review before design calculations.', 'پیش از محاسبهٔ طراحی بازبینی شوند.')}</p>`:''}
 ${data.profile_modified?`<p>${t('Duration corrections saved in VIDA; energy recalculated from saved power and count. Simultaneous peak needs a precise schedule.', 'اصلاح ساعات در ویدا ثبت شده؛ انرژی از توان و تعداد ثبت‌شده محاسبه شده است. پیک هم‌زمانی به زمان‌بندی دقیق نیاز دارد.')}</p>`:''}
 <p class="muted">${t('Source: SolarSanj. Missing values are shown as —, never estimated.','منبع: سولارسنج. مقدار ناموجود با — مشخص شده و تخمین زده نشده است.')}</p>
 <p class="muted">${t('To correct durations, send the row number and day/night hours in chat with an explicit save instruction.', 'برای اصلاح ساعات، شمارهٔ ردیف و ساعات روز و شب را در گفتگو همراه «ثبت کن» بنویسید.')}</p>
 ${data.offset>0?`<button type="button" data-vida="loads-page" data-offset="${Math.max(0,data.offset-data.limit)}">${t('Previous','قبلی')}</button>`:''}
 ${data.next_offset!=null?`<button type="button" data-vida="loads-page" data-offset="${data.next_offset}">${t('Next loads','ادامهٔ بارها')}</button>`:''}</details>`;
}
export function tilesFor(site,width=320,zoom=18) {
 const lat=Math.max(-85.05112878,Math.min(85.05112878,site.latitude)),lng=site.longitude;
 const n=2**zoom,fx=(lng+180)/360*n,fy=(1-Math.asinh(Math.tan(lat*Math.PI/180))/Math.PI)/2*n;
 const list=[];
 for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
  const rawX=Math.floor(fx)+dx,y=Math.floor(fy)+dy;if(y<0||y>=n)continue;
  const x=((rawX%n)+n)%n;
  list.push({url:`https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${zoom}/${y}/${x}`,
    left:(rawX-fx)*256+width/2,top:(y-fy)*256+120});
 }
 return list;
}
export function geometrySvg(layout,yaw=45,elevation=30) {
 const angle=yaw*Math.PI/180,tilt=elevation*Math.PI/180;
 const faces=(layout?.features || []).map(f=>({id:String(f.properties?.panel_id || ''),points:f.geometry.coordinates[0].map(([x,y,z])=>{
  const a=x*Math.cos(angle)-y*Math.sin(angle),b=x*Math.sin(angle)+y*Math.cos(angle);
  return [a,b*Math.sin(tilt)-z*Math.cos(tilt),b*Math.cos(tilt)+z*Math.sin(tilt)];
 })}));
 if(!faces.length)return '';
 const all=faces.flatMap(f=>f.points),xs=all.map(p=>p[0]),ys=all.map(p=>p[1]);
 const xmin=Math.min(...xs),ymin=Math.min(...ys),xmax=Math.max(...xs),ymax=Math.max(...ys);
 const scale=Math.min(340/Math.max(xmax-xmin,.001),210/Math.max(ymax-ymin,.001));
 faces.sort((a,b)=>a.points.reduce((n,p)=>n+p[2],0)/a.points.length-b.points.reduce((n,p)=>n+p[2],0)/b.points.length);
 const escape=s=>s.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 return `<svg viewBox="0 0 380 250" role="img" aria-label="Saved project XYZ layout" style="width:100%;background:#edf6f7;border-radius:12px">${faces.map(f=>`<polygon points="${f.points.map(p=>`${20+(p[0]-xmin)*scale},${20+(p[1]-ymin)*scale}`).join(' ')}" fill="#15668a" stroke="#9edfe5" stroke-width="1"><title>${escape(f.id)}</title></polygon>`).join('')}</svg>`;
}
export function renderViews(view,{t,esc,projectId,mapOpen=false,zoom=18}) {
 const site=view?.site,g=view?.geometry;
 return `<section class="project-views"><h3>${t('Project map and geometry','نقشه و هندسهٔ پروژه')}</h3>
 ${site?`<p dir="ltr">${esc(String(site.latitude))}, ${esc(String(site.longitude))}</p><p class="muted">${t('Location received from SolarSanj stage 1; a point does not define roof boundaries.','موقعیت دریافتی از مرحلهٔ ۱ سولارسنج؛ این نقطه مرز بام یا زمین را مشخص نمی‌کند.')}</p><button type="button" data-vida="project-map">${t('Show satellite map (Esri)','نمایش نقشهٔ ماهواره‌ای (Esri)')}</button>
 ${mapOpen?`<div id="vida-project-map" style="position:relative;width:100%;height:240px;overflow:hidden;background:#e4ecec" aria-label="Project location"><span style="position:absolute;left:50%;top:50%;z-index:2;color:#fa3151;font-size:28px;transform:translate(-50%,-60%)" aria-hidden="true">●</span></div><button type="button" data-vida="map-in">+</button><button type="button" data-vida="map-out">−</button><p id="vida-map-error" role="status"></p><small>Tiles © Esri, Maxar, Earthstar Geographics, GIS User Community</small>`:''}`:`<p>${t('Project coordinates are missing; a map location cannot be guessed from area.','مختصات پروژه موجود نیست؛ موقعیت نقشه از روی مساحت حدس زده نمی‌شود.')}</p>`}
 <h4>${t('3D layout','جانمایی سه‌بعدی')}</h4>
 ${!g&&view?.preview?.features?.length?`<p>${t('Preliminary Google Solar model using roof segment bounding boxes. Confirm the actual roof outline before layout.','مدل اولیه از کادر تقریبی بال‌های بام در Google Solar. برای جانمایی، مرز واقعی بال نصب را تأیید کنید.')}</p>${geometrySvg(view.preview)}`:''}
 ${!g&&view?.preview&&!view.preview.features?.length?`<p role="status">${t('Roof geometry was not available for this location.','دادهٔ کافی برای مدل اولیهٔ بام دریافت نشد.')}</p>`:''}
 ${g?`${g.stale?`<p role="status">${t('Project inputs changed; review this saved geometry.','ورودی‌های پروژه تغییر کرده‌اند؛ این هندسهٔ ذخیره‌شده نیازمند بازبینی است.')}</p>`:''}<div id="vida-layout-view">${geometrySvg(g.layout)}</div><label>${t('Rotation','چرخش')}<input id="vida-layout-yaw" type="range" min="0" max="360" value="45"></label><label>${t('Elevation','زاویهٔ دید')}<input id="vida-layout-elevation" type="range" min="5" max="85" value="30"></label><p>${t('Saved module count','تعداد پنل در جانمایی ورودی')}: ${esc(String(g.layout.summary.module_count))}</p>${!g.stale?`<a href="/panel/api/projects/${encodeURIComponent(projectId)}/views/layout.obj">${t('Download OBJ geometry','دریافت هندسهٔ OBJ')}</a>`:''}`:`<p>${t('A real 3D layout requires metric panel footprints and the roof/ground plane. SolarSanj area and load consumption do not define them.','برای جانمایی سه‌بعدی واقعی، مرز متریک پنل‌ها و صفحهٔ بام یا زمین لازم است. مساحت و مصارف سولارسنج، این هندسه را مشخص نمی‌کنند.')}</p>`}
 ${site?`<details><summary>${t('Confirmed site JSON format','قالب JSON مرز تأییدشده')}</summary>
 <p>${t('Use longitude then latitude in each polygon vertex. Reference height is at the Stage 1 point. Include obstacles as exclusion polygons. This calculation is for flush mounting on one surface.','در هر رأس چندضلعی ابتدا طول و سپس عرض جغرافیایی را وارد کنید. تراز مرجع مربوط به نقطهٔ مرحلهٔ ۱ است. موانع را به‌صورت چندضلعی مستثنا وارد کنید. این محاسبه برای نصب هم‌صفحه روی یک سطح است.')}</p>
 <code dir="ltr">input_crs: EPSG:4326 · confirmed: true · boundary · exclusions · module_width_m · module_length_m · setback_m · gap_m · downslope_azimuth_deg · pitch_deg · reference_height_m · orientation: portrait | landscape</code></details>`:''}
 <label>${t('Upload metric layout + plane (JSON)','بارگذاری مرز تأییدشده و مشخصات نصب یا جانمایی متریک (JSON)')}<input type="file" id="vida-layout-file" accept=".json,application/json"></label>
 <p class="muted">${t('Uses VIDA geometry projection. It does not approve roof structure or simulate shading/energy.','از موتور هندسهٔ VIDA استفاده می‌شود؛ تأیید سازه و شبیه‌سازی سایه یا انرژی نیست.')}</p></section>`;
}
export function mountProjectViews(root,view,zoom=18) {
 const box=root.querySelector('#vida-project-map');
 if(box&&view?.site){
  for(const tile of tilesFor(view.site,box.clientWidth || 320,zoom)){
   const img=document.createElement('img');img.alt='';img.referrerPolicy='no-referrer';img.src=tile.url;
   img.style.cssText=`position:absolute;width:256px;height:256px;left:${tile.left}px;top:${tile.top}px`;
   img.onerror=()=>{const error=root.querySelector('#vida-map-error');if(error)error.textContent='تصویر ماهواره‌ای دریافت نشد؛ مختصات پروژه همچنان ثبت است.';};box.append(img);
  }
 }
 const update=()=>{const target=root.querySelector('#vida-layout-view');if(target&&view?.geometry)target.innerHTML=geometrySvg(view.geometry.layout,Number(root.querySelector('#vida-layout-yaw').value),Number(root.querySelector('#vida-layout-elevation').value));};
 root.querySelector('#vida-layout-yaw')?.addEventListener('input',update);
 root.querySelector('#vida-layout-elevation')?.addEventListener('input',update);
}
