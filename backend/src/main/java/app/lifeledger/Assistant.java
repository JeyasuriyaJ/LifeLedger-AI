package app.lifeledger;

import java.util.*;
import com.fasterxml.jackson.databind.*;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.springframework.http.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.MultiValueMap;
import org.springframework.web.bind.annotation.*;
import static app.lifeledger.Api.*;
import static app.lifeledger.Catalog.*;

@RestController
@RequestMapping("/api/v1/ai/conversations")
class Assistant {
    final Records records;final JdbcTemplate db;final PrivateServices privateServices;
    Assistant(Records records,JdbcTemplate db,PrivateServices privateServices){this.records=records;this.db=db;this.privateServices=privateServices;}
    @GetMapping Object conversations(@RequestParam MultiValueMap<String,String> params){return records.list(CONVERSATIONS,owner(),params);}
    @PostMapping ResponseEntity<?> create(@RequestBody(required=false) ObjectNode body){
        if(body==null)body=com.fasterxml.jackson.databind.node.JsonNodeFactory.instance.objectNode();if(!body.has("title"))body.put("title","New conversation");
        return LedgerApi.created("ai/conversations",records.save(CONVERSATIONS,owner(),null,body));
    }
    @GetMapping("/{id}") Object detail(@PathVariable UUID id){var conversation=records.get(CONVERSATIONS,owner(),id,false);
        conversation.put("messageSummary",db.queryForMap("""
            select count(*) as "messageCount",max(created_at) as "lastMessageAt"
            from ai_messages where owner_user_id=? and conversation_id=?
            """,owner(),id));
        return data(conversation);}
    @PostMapping("/{id}/archive") Object archive(@PathVariable UUID id){
        if(db.update("update ai_conversations set archived_at=coalesce(archived_at,now()) where owner_user_id=? and id=?",owner(),id)==0)throw missing();return detail(id);
    }
    record Question(String content){}
    static final String EVIDENCE="""
        select 'bill' as type,id,provider as label,concat_ws(' ',provider,'expected bill amount',currency,amount,'next due',next_due_date) as text,null::uuid as extraction_id,null::integer as start_offset from bills where owner_user_id=? and archived_at is null
        union all select 'expense',id,coalesce(merchant,'Expense'),concat_ws(' ',merchant,description,status,'expense',currency,amount,expense_date),null,null from expenses where owner_user_id=? and archived_at is null
        union all select 'obligation',o.id,coalesce(b.provider,'Obligation'),concat_ws(' ',b.provider,'due',o.due_date,'outstanding balance',o.currency,o.amount_due-coalesce((select sum(p.amount) from payments p where p.owner_user_id=o.owner_user_id and p.obligation_id=o.id),0),o.status),null,null
          from obligations o left join bills b on b.id=o.bill_id and b.owner_user_id=o.owner_user_id where o.owner_user_id=? and o.archived_at is null and o.status<>'cancelled'
        union all select 'document',d.id,d.file_name,p.excerpt,e.id,p.start_offset
          from documents d join lateral(select id from document_extractions where document_id=d.id and owner_user_id=d.owner_user_id and status='confirmed' order by confirmed_at desc,id desc limit 1)e on true
          join lateral(select start_offset,excerpt from document_passages where owner_user_id=d.owner_user_id and extraction_id=e.id
              order by ts_rank(search_terms,(select terms from query)) desc,start_offset limit 1)p on true
          where d.owner_user_id=? and d.archived_at is null
        union all select 'warranty',w.id,a.name,concat_ws(' ',a.name,'warranty',w.provider,w.coverage,'start',w.start_date,'end',w.end_date),null,null from warranties w join assets a on a.id=w.asset_id and a.owner_user_id=w.owner_user_id
          where w.owner_user_id=? and w.archived_at is null and a.archived_at is null
        """;
    @PostMapping("/{id}/messages") @Transactional Object ask(@PathVariable UUID id,@RequestBody Question q){
        UUID user=owner();if(records.get(CONVERSATIONS,user,id,true).get("archivedAt")!=null)throw conflict("CONFLICT","Conversation is archived.");
        if(q.content()==null||q.content().isBlank()||q.content().length()>2000)throw invalid("Enter a question of up to 2000 characters.");
        if(!privateServices.workerReady())throw new Failure(503,"SERVICE_UNAVAILABLE","The assistant is disabled.");
        var sources=db.queryForList("""
            with query as (select to_tsquery('english',nullif(string_agg(quote_literal(term),' | '),'')) as terms
                from unnest(tsvector_to_array(to_tsvector('english',?))) term)
            select * from (
            """+EVIDENCE+") evidence order by ts_rank(to_tsvector('english',label||' '||text),(select terms from query)) desc,id limit 100",
            q.content(),user,user,user,user,user);
        var response=privateServices.call("/internal/answer",MediaType.APPLICATION_JSON,Map.of("owner",user,"question",q.content(),"sources",sources));
        var citations=new ArrayList<Map<String,Object>>();
        for(var citation:response.path("citations")){
            String type=citation.path("type").asText();UUID sourceId=Records.uuid(citation.path("id").asText());
            Catalog c=switch(type){case "document"->DOCUMENTS;case "bill"->BILLS;case "expense"->EXPENSES;case "obligation"->OBLIGATIONS;case "warranty"->WARRANTIES;default->throw invalid("Invalid evidence type.");};
            var verified=sources.stream().filter(s->s.get("type").equals(type)&&s.get("id").equals(sourceId)).findFirst().orElseThrow(Api::missing);
            if(records.get(c,user,sourceId,false).get("archivedAt")!=null)throw missing();
            var source=new LinkedHashMap<String,Object>();
            source.put("type",type);source.put("id",sourceId);source.put("label",verified.get("label"));
            if(type.equals("document")){
                source.put("extractionId",verified.get("extraction_id"));
                source.put("startOffset",verified.get("start_offset"));
                source.put("excerpt",verified.get("text"));
            }
            citations.add(source);
        }
        String answer=citations.isEmpty()?"I could not find sufficient evidence in your records to answer that question.":response.path("answer").asText();
        db.update("insert into ai_messages(owner_user_id,conversation_id,role,content) values(?,?,'user',?)",user,id,q.content());
        UUID message=db.queryForObject("insert into ai_messages(owner_user_id,conversation_id,role,content) values(?,?,'assistant',?) returning id",UUID.class,user,id,answer);
        for(var c:citations)db.update("insert into ai_message_sources(message_id,owner_user_id,source_type,source_id,label,extraction_id,start_offset) values(?,?,?,?,?,?,?)",message,user,c.get("type"),c.get("id"),c.get("label"),c.get("extractionId"),c.get("startOffset"));
        db.update("update ai_conversations set updated_at=now() where owner_user_id=? and id=?",user,id);return data(Map.of("id",message,"status","completed","answer",answer,"citations",citations));
    }
    @GetMapping("/{id}/messages") Object messages(@PathVariable UUID id,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size,@RequestParam org.springframework.util.MultiValueMap<String,String> query){
        ListQuery.validate(query,page,size);
        String ordering=ListQuery.order(query.get("sort"),"created_at asc","createdAt");
        records.get(CONVERSATIONS,owner(),id,false);
        var rows=db.queryForList("select id,role,content,created_at as \"createdAt\" from ai_messages where owner_user_id=? and conversation_id=? order by "+ordering+" limit ? offset ?",owner(),id,size,(long)page*size);
        for(var r:rows)r.put("citations",db.queryForList("""
            select s.source_type as type,s.source_id as id,s.label,s.extraction_id as "extractionId",
                s.start_offset as "startOffset",p.excerpt
            from ai_message_sources s left join document_passages p using(owner_user_id,extraction_id,start_offset)
            where s.owner_user_id=? and s.message_id=?
            """,owner(),r.get("id")));
        return Records.page(rows,page,size,db.queryForObject("select count(*) from ai_messages where owner_user_id=? and conversation_id=?",Long.class,owner(),id));
    }
}
