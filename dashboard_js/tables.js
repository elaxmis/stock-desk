/* Sortable, filterable dashboard tables (display only). Inlined into both pages by s3_dashboard.py; pure helpers are
   unit-tested in tests/tables_test.mjs. Every <table class=dt> (built by table() in s3_dashboard.py) gets:
   click a header to sort (asc/desc, arrow shown; '–' always last; rows keep their original rank), and, when the table
   has a sector or ticker column, a filter bar: sector dropdown (code + full name), ticker/name search, an optional
   numeric minimum (data-min = column index, data-min-label = label) and a "showing X of Y" count.
   Wide .tw table wrappers also get a synchronized top horizontal scrollbar on desktop when content overflows. */
(function(root){
var MULT={K:1e3,M:1e6,B:1e9,T:1e12};
var TOP_SCROLLS=[];
function parseSortValue(t){
  /* '–'/'' -> null; analyst text -> its upside % ('… target $112 (+12%)' -> 12); '€1,234' '$1.2B' '₹377 cr' '-3.5%' '#4' -> numbers;
     anything else -> lower-case string. */
  t=String(t==null?'':t).replace(/\u00a0/g,' ').trim();
  if(t===''||t==='–'||t==='-'||t==='n/a') return null;
  if(/target/i.test(t)){var m=t.match(/\(([+-−]?\d[\d,.]*)%\)/);return m?parseFloat(m[1].replace('−','-').replace(/,/g,'')):null}
  var s=t.replace(/^#/,'').replace(/[€$₹%\s,]/g,'').replace(/cr$/i,'').replace('−','-');
  var m2=s.match(/^([+-]?\d*\.?\d+)([KMBT])?$/i);
  if(m2) return parseFloat(m2[1])*(m2[2]?MULT[m2[2].toUpperCase()]:1);
  return t.toLowerCase();
}
function compareVals(a,b,dir){
  /* dir 1 = ascending, -1 = descending; null ('–') always last; numbers before text. */
  if(a===null&&b===null) return 0; if(a===null) return 1; if(b===null) return -1;
  var na=typeof a==='number',nb=typeof b==='number';
  if(na&&!nb) return -1; if(nb&&!na) return 1;
  return (na? (a<b?-1:a>b?1:0) : a.localeCompare(b))*dir;
}
function rowMatches(r,f){
  /* r: {sector, text, minVal}; f: {sector, q, min}. Empty filters match everything; a minimum hides '–' rows. */
  if(f.sector&&r.sector!==f.sector) return false;
  if(f.q&&String(r.text||'').toLowerCase().indexOf(String(f.q).toLowerCase().trim())<0) return false;
  var m=(f.min===''||f.min==null)?null:parseSortValue(f.min);   // '5M', '20', '50%' all work
  if(typeof m==='number'){var v=r.minVal;if(typeof v!=='number'||v<m) return false}
  return true;
}
function sortRows(rows,key,dir){
  /* stable sort of [{key:value,…}] by rows[i].vals[key] */
  return rows.map(function(r,i){return [r,i]}).sort(function(x,y){return compareVals(x[0].vals[key],y[0].vals[key],dir)||x[1]-y[1]}).map(function(x){return x[0]});
}
function syncOneScroll(item){
  var tw=item.tw, bar=item.bar, inner=item.inner;
  if(!tw||!tw.parentNode||!bar||!bar.parentNode) return;
  var sw=tw.scrollWidth, cw=tw.clientWidth;
  if(sw>cw+2){
    inner.style.width=sw+'px';
    bar.style.display='block';
    if(bar.scrollLeft!==tw.scrollLeft) bar.scrollLeft=tw.scrollLeft;
  } else {
    bar.style.display='none';
  }
}
function syncScrollbars(){
  for(var i=TOP_SCROLLS.length-1;i>=0;i--){
    if(!TOP_SCROLLS[i].tw.isConnected){TOP_SCROLLS.splice(i,1);continue;}
    syncOneScroll(TOP_SCROLLS[i]);
  }
}
function attachTopScroll(tw,doc){
  if(!tw||!tw.parentNode||tw.getAttribute('data-top-scroll')==='1') return;
  tw.setAttribute('data-top-scroll','1');
  var bar=doc.createElement('div'); bar.className='tw-top-scroll'; bar.setAttribute('aria-hidden','true');
  var inner=doc.createElement('div'); inner.className='tw-top-scroll-inner';
  bar.appendChild(inner);
  tw.parentNode.insertBefore(bar,tw);
  var lock=false;
  bar.addEventListener('scroll',function(){if(lock)return;lock=true;tw.scrollLeft=bar.scrollLeft;lock=false;},{passive:true});
  tw.addEventListener('scroll',function(){if(lock)return;lock=true;bar.scrollLeft=tw.scrollLeft;lock=false;},{passive:true});
  var item={tw:tw,bar:bar,inner:inner};
  TOP_SCROLLS.push(item);
  syncOneScroll(item);
}
function enhance(doc){
  var tables=doc.querySelectorAll('table.dt');
  for(var n=0;n<tables.length;n++) (function(tb){
    if(tb.getAttribute('data-sdt')==='1') return;
    tb.setAttribute('data-sdt','1');
    var trs=[].slice.call(tb.rows); if(!trs.length) return; var hr=trs[0], body=trs.slice(1); var hs=[].slice.call(hr.cells);
    var names=hs.map(function(h){return h.textContent.trim().toLowerCase()});
    var si=names.indexOf('sector'), ti=hs.findIndex(function(h){return h.classList.contains('stk')}), ni=Math.max(names.indexOf('company'),names.indexOf('name'));
    var mi=tb.getAttribute('data-min'); mi=mi===null?-1:parseInt(mi,10);
    var parent=tb.parentNode; var data=body.map(function(tr){
      var c=tr.cells; return {tr:tr,vals:[].map.call(c,function(td){return parseSortValue(td.textContent)}),
        sector:si>=0&&c[si]?c[si].textContent.trim():'',text:(ti>=0&&c[ti]?c[ti].textContent:'')+' '+(ni>=0&&c[ni]?c[ni].textContent:''),minVal:mi>=0&&c[mi]?parseSortValue(c[mi].textContent):null}});
    var cur={k:-1,d:1};
    hs.forEach(function(h,k){h.style.cursor='pointer';h.title='Sort by '+h.textContent.trim();var a=doc.createElement('span');a.className='sa';a.textContent=' ↕';h.appendChild(a);
      h.addEventListener('click',function(){cur.d=cur.k===k?-cur.d:1;cur.k=k;
        hs.forEach(function(x){x.querySelector('.sa').textContent=' ↕'});a.textContent=cur.d===1?' ▲':' ▼';
        var sorted=sortRows(data,k,cur.d), tbody=hr.parentNode; sorted.forEach(function(r){tbody.appendChild(r.tr)})})});
    if(si<0&&ti<0) return;
    var bar=doc.createElement('div'); bar.className='fb'; var f={sector:'',q:'',min:''};
    var cnt=doc.createElement('span'); cnt.className='note';
    function apply(){var shown=0;data.forEach(function(r){var ok=rowMatches(r,f);r.tr.style.display=ok?'':'none';if(ok)shown++});cnt.textContent='showing '+shown+' of '+data.length;syncScrollbars();}
    if(si>=0){var sel=doc.createElement('select'),seen={};sel.innerHTML='<option value="">all sectors</option>';
      data.forEach(function(r){var td=r.tr.cells[si];if(r.sector&&r.sector!=='–'&&!seen[r.sector])seen[r.sector]=(td&&td.title)||r.sector});
      Object.keys(seen).sort().forEach(function(c){var o=doc.createElement('option');o.value=c;o.textContent=c+' · '+seen[c];sel.appendChild(o)});
      sel.addEventListener('change',function(){f.sector=sel.value;apply()});bar.appendChild(sel)}
    if(ti>=0){var q=doc.createElement('input');q.type='search';q.placeholder='ticker or name';q.addEventListener('input',function(){f.q=q.value;apply()});bar.appendChild(q)}
    if(mi>=0){var mn=doc.createElement('input');mn.type='text';mn.size=16;mn.placeholder=tb.getAttribute('data-min-label')||'minimum';mn.title=mn.placeholder+(tb.getAttribute('data-min-hint')?' ('+tb.getAttribute('data-min-hint')+')':'');
      mn.addEventListener('input',function(){f.min=mn.value;apply()});bar.appendChild(mn)}
    bar.appendChild(cnt); parent.parentNode.insertBefore(bar,parent); apply();
  })(tables[n]);
  var tws=doc.querySelectorAll('.tw');
  for(var i=0;i<tws.length;i++) attachTopScroll(tws[i],doc);
  syncScrollbars();
}
var api={parseSortValue:parseSortValue,compareVals:compareVals,rowMatches:rowMatches,sortRows:sortRows,enhance:enhance,syncScrollbars:syncScrollbars};
if(typeof module!=='undefined'&&module.exports) module.exports=api;
else {root.StockDeskTables=api; if(root.document){
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){enhance(document)});else enhance(document);
  root.addEventListener('resize',syncScrollbars,{passive:true});
}}
})(this);
