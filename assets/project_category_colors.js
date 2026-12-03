/* Named colors remain stable under filtering, sorting and monthly/weekly grouping. */
function categoryKey(value){return String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/\s+/g,' ').trim()}
function categoryColor(name){const key=categoryKey(name),pair=Object.entries(D.categoryColors||{}).find(([label])=>categoryKey(label)===key);return pair?pair[1]:'#667C8C'}
