package app.lifeledger;

import java.util.*;
import java.io.*;
import java.time.*;
import java.security.*;
import java.nio.charset.StandardCharsets;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.http.*;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import com.fasterxml.jackson.databind.*;
import software.amazon.awssdk.core.sync.RequestBody;
import software.amazon.awssdk.services.s3.model.*;
import static app.lifeledger.Api.*;
import static app.lifeledger.Catalog.DOCUMENTS;

@RestController
@RequestMapping("/api/v1/documents")
class Documents {
    final Records records;final JdbcTemplate db;final PrivateServices services;final ObjectMapper json;final Audit audit;
    Documents(Records records,JdbcTemplate db,PrivateServices services,ObjectMapper json,Audit audit){this.records=records;this.db=db;this.services=services;this.json=json;this.audit=audit;}
    record Upload(String fileName,String mimeType,long sizeBytes){}
    record Complete(String contentHash){}
    record Process(boolean force){}
    record Review(JsonNode corrections){}
    record Reject(String reason){}
    String key(UUID owner,UUID doc,boolean staged){return owner+"/"+doc+(staged?"/upload":"/original");}
    @PostMapping("/upload-session") @Transactional ResponseEntity<?> upload(@org.springframework.web.bind.annotation.RequestBody Upload u){
        services.requireStorage();if(u.fileName()==null||u.fileName().isBlank()||u.fileName().length()>220||u.mimeType()==null||!Set.of("application/pdf","image/jpeg","image/png").contains(u.mimeType())||u.sizeBytes()<1||u.sizeBytes()>services.maxBytes)throw invalid("Choose a supported PDF, JPEG or PNG within the upload size limit.");
        UUID id=UUID.randomUUID(),user=owner();
        db.update("insert into documents(id,owner_user_id,object_key,file_name,mime_type,size_bytes) values(?,?,?,?,?,?)",id,user,key(user,id,false),u.fileName(),u.mimeType(),u.sizeBytes());
        var req=PutObjectRequest.builder().bucket(services.bucket).key(key(user,id,true)).contentType(u.mimeType()).contentLength(u.sizeBytes()).build();
        var url=services.signer.presignPutObject(p->p.signatureDuration(Duration.ofMinutes(5)).putObjectRequest(req));
        var out=Map.of("documentId",id,"uploadUrl",url.url().toString(),"uploadHeaders",Map.of("Content-Type",u.mimeType()),"expiresAt",url.expiration());
        return ResponseEntity.created(java.net.URI.create("/api/v1/documents/"+id)).body(data(out));
    }
    byte[] bytes(UUID user,UUID id,boolean staging){
        try(var stream=services.storage.getObject(GetObjectRequest.builder().bucket(services.bucket).key(key(user,id,staging)).build())){
            if(stream.response().contentLength()>services.maxBytes)throw invalid("Upload exceeds size limit.");
            byte[] bytes=stream.readNBytes(services.maxBytes+1);if(bytes.length>services.maxBytes)throw invalid("Upload exceeds size limit.");return bytes;
        }catch(IOException|software.amazon.awssdk.core.exception.SdkException e){throw new Failure(503,"SERVICE_UNAVAILABLE","Uploaded object is unavailable in private storage.");}
    }
    static String mime(byte[] b){
        if(b.length>=5&&new String(b,0,5,StandardCharsets.US_ASCII).equals("%PDF-"))return "application/pdf";
        if(b.length>=8&&Arrays.equals(Arrays.copyOf(b,8),HexFormat.of().parseHex("89504e470d0a1a0a")))return "image/png";
        if(b.length>=3&&(b[0]&255)==255&&(b[1]&255)==216&&(b[2]&255)==255)return "image/jpeg";
        return "";
    }
    @PostMapping("/{id}/complete") @Transactional @ResponseStatus(HttpStatus.ACCEPTED) Object complete(@PathVariable UUID id,@org.springframework.web.bind.annotation.RequestBody Complete c) throws NoSuchAlgorithmException{
        services.requireStorage();UUID user=owner();var d=records.get(DOCUMENTS,user,id,true);
        if(d.get("archivedAt")!=null)throw conflict("CONFLICT","Document archived.");
        if(!d.get("status").equals("pending_upload")){
            if(Objects.equals(d.get("contentHash"),c.contentHash()))return data(d);throw conflict("CONFLICT","Upload already completed.");
        }
        byte[] b=bytes(user,id,true);String hash=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b));
        if(b.length!=((Number)d.get("sizeBytes")).longValue()||!mime(b).equals(d.get("mimeType"))||!hash.equals(c.contentHash()))throw invalid("File content, length or checksum does not match.");
        db.update("update documents set content_hash=?,status='uploaded',updated_at=now() where owner_user_id=? and id=?",hash,user,id);
        // Store verified bytes under a key the client's reusable upload URL cannot overwrite.
        services.storage.putObject(PutObjectRequest.builder().bucket(services.bucket).key(key(user,id,false)).contentType(mime(b)).build(),RequestBody.fromBytes(b));
        if(services.workerReady())queue(user,id);return data(records.get(DOCUMENTS,user,id,false));
    }
    UUID queue(UUID user,UUID id){
        db.update("update documents set status='processing',updated_at=now() where id=? and owner_user_id=?",id,user);
        return db.queryForObject("insert into extraction_jobs(owner_user_id,document_id) values(?,?) on conflict(document_id) where status in ('queued','processing') do update set document_id=excluded.document_id returning id",UUID.class,user,id);}
    @GetMapping("/{id}/processing-status") Object processingStatus(@PathVariable UUID id){
        UUID user=owner();
        records.get(DOCUMENTS,user,id,false);
        var rows=db.queryForList("""
            select id,status,attempts,last_error_code as "errorCode",created_at as "createdAt",
                case when status='queued' and attempts>0 then available_at end as "retryAt"
            from extraction_jobs where owner_user_id=? and document_id=?
            order by created_at desc,id desc limit 1
            """,user,id);
        return Collections.singletonMap("data",rows.isEmpty()?null:rows.getFirst());
    }
    @GetMapping("/{id}/download") Object download(@PathVariable UUID id){
        services.requireStorage();var d=records.get(DOCUMENTS,owner(),id,false);if(d.get("contentHash")==null)throw conflict("CONFLICT","Upload incomplete.");
        var req=GetObjectRequest.builder().bucket(services.bucket).key(key(owner(),id,false)).responseContentDisposition("attachment").build();
        var url=services.signer.presignGetObject(p->p.signatureDuration(Duration.ofMinutes(5)).getObjectRequest(req));return data(Map.of("downloadUrl",url.url().toString(),"expiresAt",url.expiration()));
    }
    @PostMapping("/{id}/process") @Transactional @ResponseStatus(HttpStatus.ACCEPTED) Object process(@PathVariable UUID id,@org.springframework.web.bind.annotation.RequestBody(required=false) Process request){
        var d=records.get(DOCUMENTS,owner(),id,true);services.requireStorage();
        if(!services.workerReady())throw new Failure(503,"SERVICE_UNAVAILABLE","Local document processing is disabled.");
        if(d.get("contentHash")==null||d.get("archivedAt")!=null)throw conflict("CONFLICT","An active, completed upload is required.");
        if(Set.of("needs_review","processed").contains(d.get("status"))&&(request==null||!request.force()))return data(d);
        return data(Map.of("jobId",queue(owner(),id),"status","queued"));
    }
    @Scheduled(fixedDelayString="${EXTRACTION_INTERVAL_MS:3000}") @Transactional public void work(){
        if(!services.workerReady()||services.storage==null)return;
        var jobs=db.queryForList("""
          select j.id,j.document_id,j.owner_user_id,j.attempts,d.mime_type from extraction_jobs j join documents d on d.id=j.document_id
          where j.status='queued' and d.archived_at is null and j.available_at<=now() order by j.created_at limit 1 for update of j,d skip locked
          """);
        if(jobs.isEmpty())return;var job=jobs.getFirst();UUID user=(UUID)job.get("owner_user_id"),id=(UUID)job.get("document_id");
        try{
            JsonNode extraction=services.call("/internal/extract",MediaType.parseMediaType(job.get("mime_type").toString()),bytes(user,id,false));
            JsonNode confidence=extraction.get("confidence");
            db.update("insert into document_extractions(owner_user_id,document_id,provider,model,version,status,result,confidence) values(?,?,?,?,?,'needs_review',?::jsonb,?::jsonb)",user,id,extraction.path("provider").asText(),extraction.path("model").asText(),extraction.path("version").asText(),extraction.path("result").toString(),confidence==null||confidence.isNull()?null:confidence.toString());
            db.update("update documents set status='needs_review',updated_at=now() where id=?",id);db.update("update extraction_jobs set status='complete',attempts=attempts+1,last_error_code=null where id=?",job.get("id"));
        }catch(Failure e){
            boolean retry=e.status>=500&&((Number)job.get("attempts")).intValue()<2;
            db.update("update extraction_jobs set attempts=attempts+1,status=?,last_error_code=?,available_at=now()+interval '10 seconds' where id=?",retry?"queued":"failed",e.code,job.get("id"));
            if(!retry)db.update("update documents set status='failed',updated_at=now() where id=?",id);
        }
    }
    Map<String,Object> extraction(java.sql.ResultSet rs) throws java.sql.SQLException{
        var out=new LinkedHashMap<String,Object>();for(String k:List.of("id","documentId","provider","model","version","status","result","corrections","confidence","error","createdAt","confirmedAt","rejectedAt"))out.put(k,records.decode(rs,Catalog.column(k)));return out;
    }
    @GetMapping("/{id}/extractions") Object extracts(@PathVariable UUID id,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size,@RequestParam org.springframework.util.MultiValueMap<String,String> query){
        ListQuery.validate(query,page,size);
        String ordering=ListQuery.order(query.get("sort"),"created_at desc","createdAt","status");
        records.get(DOCUMENTS,owner(),id,false);
        return Records.page(db.query("select * from document_extractions where owner_user_id=? and document_id=? order by "+ordering+" limit ? offset ?",(rs,i)->extraction(rs),owner(),id,size,(long)page*size),page,size,db.queryForObject("select count(*) from document_extractions where owner_user_id=? and document_id=?",Long.class,owner(),id));
    }
    @PostMapping("/{id}/extractions/{ex}/confirm") @Transactional Object confirm(@PathVariable UUID id,@PathVariable UUID ex,@org.springframework.web.bind.annotation.RequestBody(required=false) Review r){
        JsonNode corrections=r==null?null:r.corrections();if(corrections!=null&&(!corrections.isObject()||corrections.toString().length()>64000))throw invalid("Invalid corrections.");
        return review(id,ex,true,corrections);
    }
    @PostMapping("/{id}/extractions/{ex}/reject") @Transactional Object reject(@PathVariable UUID id,@PathVariable UUID ex,@org.springframework.web.bind.annotation.RequestBody(required=false) Reject r){return review(id,ex,false,null);}
    Object review(UUID id,UUID ex,boolean accept,JsonNode corrections){
        var doc=records.get(DOCUMENTS,owner(),id,true);if(doc.get("archivedAt")!=null)throw conflict("CONFLICT","Document archived.");
        var rows=db.query("select * from document_extractions where owner_user_id=? and document_id=? and id=? for update",(rs,i)->extraction(rs),owner(),id,ex);
        if(rows.isEmpty())throw missing();if(!"needs_review".equals(rows.getFirst().get("status")))throw conflict("CONFLICT","Extraction already reviewed.");
        db.update("update document_extractions set status=?,corrections=?::jsonb,"+(accept?"confirmed_at":"rejected_at")+"=now(),updated_at=now() where id=?",accept?"confirmed":"rejected",corrections==null?null:corrections.toString(),ex);
        db.update("update documents set status='processed',updated_at=now() where id=?",id);
        if(accept)db.update("""
            insert into document_passages(owner_user_id,extraction_id,start_offset,excerpt)
            select e.owner_user_id,e.id,p.start_offset,p.excerpt from document_extractions e
            cross join lateral reviewed_passages(e.result,e.corrections) p where e.id=? and e.owner_user_id=?
            """,ex,owner());
        audit.record(owner(),accept?"confirm_extraction":"reject_extraction","document_extractions",ex);
        return data(db.query("select * from document_extractions where id=?",(rs,i)->extraction(rs),ex).getFirst());
    }
}
