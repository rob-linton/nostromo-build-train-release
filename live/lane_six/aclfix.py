import re,sys
B='/var/tmp/l6rd/wt-acl/backend/crates/sample_project-api/tests/'
def rd(f): return open(B+f+'.rs').read()
def sub1(t,a,b,n=1):
    assert t.count(a)==n,(a[:80],t.count(a)); return t.replace(a,b)
SQLF='''sqlx::query(
        "UPDATE folders SET has_custom_acl = true, acl_anchor_id = $1 WHERE folder_id = $1",
    )
    .bind(%s)
    .execute(%s)
    .await
    .expect("%s");'''
def route(srv,fid,tok,ind='    '):
    return f'''// Its own list, made as the product makes it: a copy of the parent's, which holds the administrator alone here.
    let own = {srv}
        .post(&format!("/api/v1/folders/{{{fid}}}/permissions/break"))
        .add_header("Authorization", format!("Bearer {{}}", {tok}))
        .await;
    own.assert_status_ok();'''
for f in ['vector_right_to_erasure_tests','vector_multi_segment_governance_tests','vector_flip_race_stress_tests','vector_failclosed_dependency_tests']:
    t=rd(f)
    t=sub1(t,SQLF%('f_doc','&pool','custom-acl folder'),route('server','f_doc','token'))
    t,n=re.subn(r"let upload = \|name: &'static str, content: (&'static str|String)\| \{",r"let upload = |name: &'static str, content: \1, folder: Uuid| {",t); assert n==1
    t=sub1(t,'        let folder = root_folder_id.clone();\n','')
    for nm,an in (('restricted','f_doc'),('public','root')):
        t,n=re.subn(r'(let fid_%s = upload\("%s\.txt", )(DOC_\w+|doc\(\w+\))\)\.await;\n    sqlx::query\("UPDATE files SET acl_anchor_id = \$1 WHERE file_id = \$2"\)\n        \.bind\(%s\)\n        \.bind\(fid_%s\)\n        \.execute\(&pool\)\n        \.await\n        \.expect\("anchor %s"\);\n'%(nm,nm,an,nm,nm),r'\1\2, %s).await;\n'%an,t); assert n==1,(f,nm)
    open(B+f+'.rs','w').write(t)
for f in ['vector_autosync_governance_tests','vector_autosync_lifecycle_e2e_tests','vector_autosync_realembed_e2e_tests']:
    t=rd(f)
    t=sub1(t,SQLF%('g','&ctx.pool','make custom-acl folder'),route('ctx\n        .server','g','ctx.token'))
    # drop the helper
    t,n=re.subn(r'(///[^\n]*\n)*async fn set_file_anchor\(.*?\n\}\n\n?','',t,flags=re.S); assert n==1
    # restricted uploads go into the restricted folder
    t,n=re.subn(r'(let (\w+) = upload_file\(\n        &ctx,\n        )&ctx\.root_folder_id(,\n(?:(?!upload_file).)*?\.await;\n)    set_file_anchor\(&ctx, \2, f_doc\)\.await;\n',r'\1&f_doc.to_string()\3',t,flags=re.S); print(f,'restricted',n)
    t,n=re.subn(r'    set_file_anchor\(&ctx, \w+, root\)\.await;\n','',t); print(f,'root',n)
    assert 'set_file_anchor' not in t
    open(B+f+'.rs','w').write(t)
f='pr_2026_11_01_vector_rag_licensed_e2e_tests'; t=rd(f)
t=sub1(t,SQLF%('g','pool','custom-acl folder'),route('server','g','token'))
t,n=re.subn(r'async fn set_file_anchor\(.*?\n\}\n\n?','',t,flags=re.S); assert n==1
t=sub1(t,'upload_file(&server, &token, lib, root, "restricted.txt", DOC_RESTRICTED)','upload_file(&server, &token, lib, f_doc, "restricted.txt", DOC_RESTRICTED)')
t,n=re.subn(r'    set_file_anchor\(&pool, \w+, \w+\)\.await;\n','',t); assert n==3
t=sub1(t,'''    token: &str,
    pool: &sqlx::PgPool,
    library_id: Uuid,
    root: Uuid,
) -> Uuid {''','''    token: &str,
    library_id: Uuid,
    root: Uuid,
) -> Uuid {''')
t=sub1(t,'make_custom_acl_folder(&server, &token, &pool, lib, root)','make_custom_acl_folder(&server, &token, lib, root)')
open(B+f+'.rs','w').write(t)
