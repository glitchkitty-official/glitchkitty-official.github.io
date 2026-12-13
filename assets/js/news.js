/* Local search, category/year filtering and sorting for the static News archive. */
(() => {
  "use strict";
  const root=document.querySelector("[data-news-archive]");
  if(!root)return;
  const form=root.querySelector("[data-news-filters]");
  const search=root.querySelector("[data-news-search]");
  const category=root.querySelector("[data-news-category]");
  const year=root.querySelector("[data-news-year]");
  const sort=root.querySelector("[data-news-sort]");
  const clear=root.querySelector("[data-news-clear]");
  const grid=root.querySelector("[data-news-grid]");
  const featuredSection=root.querySelector("[data-featured-section]");
  const archiveEmpty=root.querySelector("[data-archive-empty]");
  const noResults=root.querySelector("[data-no-results]");
  const latestEmpty=root.querySelector("[data-latest-empty]");
  const status=root.querySelector("[data-results-status]");
  const yearsList=root.querySelector("[data-archive-years]");
  const yearsEmpty=root.querySelector("[data-archive-years-empty]");
  if(!form||!search||!category||!year||!sort||!grid)return;

  const cards=Array.from(root.querySelectorAll("[data-news-card]"));
  const featured=cards.find(card=>card.hasAttribute("data-featured-article"))||null;
  const gridCards=cards.filter(card=>!card.hasAttribute("data-featured-article"));
  const language=document.documentElement.lang.toLowerCase().startsWith("ru")?"ru":"en";
  const messages=language==="ru"
    ?{all:"Все годы",noArticles:"Публикаций пока нет",noArticlesCopy:"Здесь появятся официальные новости, объявления и заметки Glitch Kitty.",noResults:"Ничего не найдено",noResultsCopy:"Измени поисковый запрос или параметры фильтрации.",noLatest:"Новых публикаций пока нет.",yearsEmpty:"Архив по годам появится после первых публикаций."}
    :{all:"All years",noArticles:"No publications yet",noArticlesCopy:"Official news, announcements and notes from Glitch Kitty will appear here.",noResults:"No results found",noResultsCopy:"Try changing your search query or filter settings.",noLatest:"There are no latest publications yet.",yearsEmpty:"Year navigation will appear after the first publications."};

  const dateOf=card=>{
    const raw=card.getAttribute("data-date")||"";
    const parsed=new Date(raw+(raw.length===10?"T00:00:00":""));
    return Number.isNaN(parsed.getTime())?null:parsed;
  };
  const searchableText=card=>[
    card.getAttribute("data-search")||"",
    card.querySelector("h2,h3,[data-article-title]")?.textContent||"",
    card.querySelector("[data-article-excerpt]")?.textContent||"",
    card.querySelector("[data-article-category]")?.textContent||"",
    card.textContent||""
  ].join(" ").toLocaleLowerCase(language);

  const validDates=cards.map(dateOf).filter(Boolean);
  const years=Array.from(new Set(validDates.map(date=>date.getFullYear()))).sort((a,b)=>b-a);
  if(years.length){
    year.replaceChildren();
    const all=document.createElement("option");
    all.value="";
    all.textContent=messages.all;
    year.append(all);
    years.forEach(value=>{
      const option=document.createElement("option");
      option.value=String(value);
      option.textContent=String(value);
      year.append(option);
    });
    if(yearsList){
      yearsList.replaceChildren();
      years.forEach(value=>{
        const item=document.createElement("li");
        const link=document.createElement("a");
        link.className="news-year-link";
        link.href="#latest-publications";
        link.textContent=String(value);
        link.setAttribute("data-year-link",String(value));
        item.append(link);
        yearsList.append(item);
      });
      yearsList.hidden=false;
    }
    if(yearsEmpty)yearsEmpty.hidden=true;
  }else{
    if(yearsList)yearsList.hidden=true;
    if(yearsEmpty)yearsEmpty.textContent=messages.yearsEmpty;
  }

  function matches(card){
    const query=search.value.trim().toLocaleLowerCase(language);
    const selectedCategory=category.value;
    const selectedYear=year.value;
    const date=dateOf(card);
    return (!query||searchableText(card).includes(query))
      &&(!selectedCategory||card.getAttribute("data-category")===selectedCategory)
      &&(!selectedYear||(date&&date.getFullYear()===Number(selectedYear)));
  }

  function applyFilters(){
    const visible=cards.filter(matches);
    cards.forEach(card=>{card.hidden=!matches(card);});
    const visibleGrid=gridCards.filter(matches);
    const direction=sort.value==="oldest"?1:-1;
    const sortedGrid=[...gridCards].sort((a,b)=>{
      const aDate=dateOf(a)?.getTime()??0;
      const bDate=dateOf(b)?.getTime()??0;
      return (aDate-bDate)*direction;
    });
    sortedGrid.forEach(card=>grid.append(card));

    const hasArticles=cards.length>0;
    const hasVisible=visible.length>0;
    if(archiveEmpty)archiveEmpty.hidden=hasArticles;
    if(noResults)noResults.hidden=!hasArticles||hasVisible;
    if(latestEmpty)latestEmpty.hidden=gridCards.length>0||cards.length===0;
    if(featuredSection)featuredSection.hidden=!featured||featured.hidden;
    if(status)status.textContent=hasArticles
      ?(language==="ru"?"Показано публикаций: ":"Publications shown: ")+visible.length
      :"";
  }

  form.addEventListener("submit",event=>event.preventDefault());
  form.addEventListener("input",applyFilters);
  form.addEventListener("change",applyFilters);
  if(clear){
    clear.addEventListener("click",()=>{
      search.value="";
      category.value="";
      year.value="";
      sort.value="newest";
      applyFilters();
      search.focus();
    });
  }
  if(yearsList){
    yearsList.addEventListener("click",event=>{
      const link=event.target.closest("[data-year-link]");
      if(!link)return;
      event.preventDefault();
      year.value=link.getAttribute("data-year-link");
      applyFilters();
      root.querySelector("#latest-publications")?.scrollIntoView({block:"start"});
    });
  }
  if(archiveEmpty){
    const title=archiveEmpty.querySelector("strong");
    const copy=archiveEmpty.querySelector("p");
    if(title)title.textContent=messages.noArticles;
    if(copy)copy.textContent=messages.noArticlesCopy;
  }
  if(noResults){
    const title=noResults.querySelector("strong");
    const copy=noResults.querySelector("p");
    if(title)title.textContent=messages.noResults;
    if(copy)copy.textContent=messages.noResultsCopy;
  }
  if(latestEmpty)latestEmpty.textContent=messages.noLatest;
  applyFilters();
})();
