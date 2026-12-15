package app.lifeledger;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import org.springframework.util.MultiValueMap;

final class ListQuery {
    private ListQuery(){}

    static Api.Failure malformed(String message){
        return new Api.Failure(400,"MALFORMED_REQUEST",message);
    }

    static void validate(MultiValueMap<String,String> params,int page,int size,String... filterNames){
        if(page<0||size<1||size>100)throw malformed("Invalid page.");
        var filters=Set.of(filterNames);
        for(var entry:params.entrySet()){
            String name=entry.getKey();
            if(name.equals("sort"))continue;
            if(!Set.of("page","size").contains(name)&&!filters.contains(name))throw malformed("Unsupported filter.");
            if(entry.getValue().size()!=1)throw malformed("Repeated filter.");
        }
    }

    static String order(List<String> sorts,String fallback,String... allowedFields){
        var terms=new ArrayList<String>();
        var fields=Set.of(allowedFields);
        if(sorts!=null)for(String sort:sorts){
            String[] parts=sort.split(",",-1);
            if(parts.length!=2||!fields.contains(parts[0])||!Set.of("asc","desc").contains(parts[1]))
                throw malformed("Invalid sort.");
            terms.add(Catalog.column(parts[0])+" "+parts[1]);
        }
        if(terms.isEmpty())terms.add(fallback);
        terms.add("id asc");
        return String.join(",",terms);
    }
}
