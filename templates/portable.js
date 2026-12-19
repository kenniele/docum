(function () {
  'use strict';
  const byId = id => document.getElementById(id);
  const data = JSON.parse(byId('data').textContent);
  const editor = byId('row');
  const original = editor.defaultValue;
  const cells = line => line.trim().split('|').slice(1,-1).map(s => s.trim());
  let actual = null;
  let compiled;

  function route() {
    const target = byId(location.hash.slice(1)) || byId('docs');
    const page = target.closest('main > section') || byId('lab');
    document.querySelectorAll('main > section').forEach(section => section.hidden = section !== page);
    document.querySelectorAll('nav a').forEach(a => {
      const current = page.id === 'op' && target.id === 'op-sequence' ? '#op-sequence' :
        (page.classList.contains('reading') && page.id !== 'matrix' ? '#docs' : '#' + page.id);
      if (a.hash === current) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
    document.querySelectorAll('.focus').forEach(el => el.classList.remove('focus'));
    if (page === target || !page.contains(target)) window.scrollTo(0,0);
    else {
      const el = target.closest('tr,p') || target;
      el.classList.add('focus');
      const top = el.getBoundingClientRect().top + window.scrollY;
      window.scrollTo(0,top - document.querySelector('header').offsetHeight - 14);
    }
  }
  window.addEventListener('hashchange', route);
  document.addEventListener('click', event => {
    const a = event.target.closest('a[href^="#"]');
    if (a && a.hash === location.hash) {event.preventDefault(); route();}
  });
  const pdfLinks = {};
  document.querySelectorAll('[data-pdf]').forEach(button => button.onclick = () => {
    const key = button.dataset.pdf;
    if (!pdfLinks[key]) pdfLinks[key] = URL.createObjectURL(new Blob([bytes('pdf-' + key)], {type:'application/pdf'}));
    window.open(pdfLinks[key], '_blank', 'noopener');
  });
  function bytes(id) {
    const raw = atob(byId(id).textContent.trim());
    const buf = new Uint8Array(raw.length);
    for (let i=0; i<buf.length; i++) buf[i] = raw.charCodeAt(i);
    return buf;
  }

  function showState(state, title, detail) {
    byId('lab').dataset.state = state;
    byId('status').textContent = title;
    byId('reason').textContent = detail;
  }
  function parse() {
    const row = editor.value.trim();
    const values = cells(row);
    if (!/^\|[^\n]+\|$/.test(row) || values.length !== 3 || values[0] !== 'R02' || !values[1]) return {};
    const limits = values[2].match(/строго меньше (\d{1,4}) с\. При возрасте от (\d{1,4}) с/);
    if (!limits || !Number(limits[1]) || limits[1] !== limits[2]) return {values};
    return {values, limit:Number(limits[1])};
  }
  function preview() {
    const {values,limit} = parse();
    byId('seconds').textContent = limit || '—';
    const row = byId('preview');
    row.textContent = '';
    for (const text of values || ['—','Ошибка структуры','Нужны три ячейки строки Markdown.']) {
      const td = document.createElement('td');
      td.textContent = text;
      row.appendChild(td);
    }
    const changed = editor.value !== original;
    byId('diff').textContent = changed ? 'Исходная строка: ' + original : 'Строка совпадает с исходником ТЗ.';
    showState('ready',changed ? 'Есть изменения' : 'Исходная редакция',
      changed ? 'Нажмите «Проверить», чтобы сверить строку с комплектом.' : 'Измените оба числа в строке или подставьте 90 с одной кнопкой.');
    byId('comparison').textContent = 'Порог отсчитывается от последнего успешного подтверждения.';
  }
  function check() {
    const {values,limit} = parse();
    if (!limit) {
      showState('fail','Ошибка в строке R02','Сохраните три ячейки и два одинаковых положительных порога в секундах.');
      return;
    }
    const baseline = cells(original);
    const docs = ['pz-algorithm','op-cache','rp-features'].map(id => {
      let node = byId(id).nextElementSibling;
      while (node && !/^H[23]$/.test(node.tagName)) {
        const match = node.textContent.match(/строго меньше (\d+) с/);
        if (match) return Number(match[1]);
        node = node.nextElementSibling;
      }
    });
    const output = actual === null ? data.reference : actual;
    const at60 = (output.match(/^60 с +(\S+)/m) || [])[1];
    const expected = limit <= 60 ? 'false/default/0' : 'true/snapshot/7';
    const origin = actual === null ? 'эталону' : 'запуску Go';
    byId('comparison').textContent = 'В 60 с по черновику — ' + expected + ', по ' + origin + ' — ' + at60 + '.';
    if (values[1] !== baseline[1] || values[2] !== baseline[2].replace(/60 с/g, limit + ' с')) {
      showState('fail','Изменён текст правила','В этом опыте можно менять только срок действия снимка в двух местах.');
    } else if (docs.some(t => t !== limit) || at60 !== expected || output !== data.reference ||
               !byId('tz-T04').closest('tr').textContent.includes('В ' + limit + ' с получено false/default/0')) {
      showState('fail','R02 · Расхождение','В черновике ТЗ — ' + limit + ' с. В остальных документах — ' + Array.from(new Set(docs)).join(', ') + ' с. Проверьте T04.');
    } else {
      showState('pass','R02 · Проверка пройдена','Порог совпадает с тремя документами, T04 и ' + (actual === null ? 'эталоном.' : 'выводом Go.'));
    }
  }
  editor.oninput = preview;
  byId('breakRule').onclick = () => {editor.value = original.replace(/60 с/g,'90 с'); preview();};
  byId('reset').onclick = () => {editor.value = original; preview();};
  byId('check').onclick = check;
  byId('file').onchange = () => {
    const file = byId('file').value;
    byId('listing').textContent = data.sources[file];
    byId('context').textContent = file === 'docs/espd/rp.md' ?
      'Найдите {{main}} и {{output}}. При сборке их заменяют код и проверенный вывод Go.' :
      'Исходный файл из комплекта. Изменения в практикуме хранятся отдельно.';
  };

  // Виртуальные файлы позволяют запускать исходный cmd/demo с os.ReadFile без доступа к диску.
  async function runGo() {
    const go = new Go();
    const fs = window.fs;
    const opened = new Map();
    const encoder = new TextEncoder();
    const decoder = new TextDecoder();
    let fd = 2, output = '', errors = '', exitCode = 0;
    fs.open = (path, flags, perm, done) => {
      if (!Object.prototype.hasOwnProperty.call(data.snapshots,path)) return done(new Error('Нет снимка'));
      opened.set(++fd, {offset:0, bytes:encoder.encode(data.snapshots[path])});
      done(null,fd);
    };
    fs.read = (id, buf, pos, len, offset, done) => {
      const f = opened.get(id);
      const part = f.bytes.subarray(f.offset, f.offset + len);
      buf.set(part,pos);
      f.offset += part.length;
      done(null,part.length);
    };
    fs.fstat = (id,done) => done(null,{
      isDirectory:()=>false, mode:0o100444, size:opened.get(id).bytes.length, nlink:1,
      dev:0,ino:id,uid:0,gid:0,rdev:0,blksize:4096,blocks:1,atimeMs:0,mtimeMs:0,ctimeMs:0
    });
    fs.close = (id,done) => {opened.delete(id); done(null);};
    fs.writeSync = (id,buf) => {
      if (id === 1) output += decoder.decode(buf,{stream:true});
      else errors += decoder.decode(buf);
      return buf.length;
    };
    go.exit = code => {exitCode = code;};
    if (!compiled) compiled = await WebAssembly.compile(bytes('wasm'));
    const instance = await WebAssembly.instantiate(compiled,go.importObject);
    await go.run(instance);
    if (exitCode || errors || !output) throw new Error(errors || 'Go завершился без результата');
    return output + decoder.decode();
  }
  byId('run').onclick = async function () {
    this.disabled = true;
    byId('execution').textContent = 'Запускается Go в WebAssembly…';
    try {
      actual = await runGo();
      byId('execution').textContent = 'Результат запуска Go · WebAssembly';
    } catch (error) {
      actual = null;
      byId('execution').textContent = 'Запуск недоступен. Показан эталон из руководства.';
      if (window.WebAssembly) console.warn(error);
    } finally {
      this.disabled = false;
      byId('result').textContent = actual === null ? data.reference : actual;
      check();
    }
  };
  byId('file').onchange();
  preview();
  route();
})();
