// SPDX-License-Identifier: MIT
#include "device_management/pi_pair_owner.hpp"
#include "device_management/controller_retirement.hpp"
#include <cerrno>
#include <filesystem>
#include <iostream>
#include <sys/wait.h>
#include <unistd.h>
using namespace wsprrypi;
namespace {
unsigned checks{};void check(bool value){++checks;if(!value)throw std::runtime_error("pair owner check "+std::to_string(checks));}
std::string id(char c){return std::string(32,c);}
void damaged_history(const std::string &root,bool selector,bool during){
    const auto prefix=root+(selector?"/selector":"/catalog")+(during?"-during":"-before");
    PiPairOwner owner(prefix,id('a'));
    ControllerRetirementBook book(prefix+"-retirement",prefix+"-assignments.json",id('a'),
        nlohmann::json::array(),{},[&](PiPairInitializationProof proof){owner.provision(std::move(proof));});
    std::string path;
    owner.with_backup_files([&](const auto &files){
        path=files.at(selector?"pairing/selector.json":"pairing/peers.json");
    });
    if(!during)check(std::filesystem::remove(path));
    const char *operation="pair_owner";
    bool refused=false,entered=false;
    try{
        owner.with_backup_files([&](const auto &){entered=true;check(std::filesystem::remove(path));},&operation);
    }catch(const std::system_error &){throw;}
    catch(const std::runtime_error &){refused=true;}
    check(refused&&entered==during&&!std::filesystem::exists(path));
    check(operation==std::string(during?"verify_pair_":"pair_")+(selector?"selector":"catalog"));
    check(!owner.reopen_history());
    entered=false;refused=false;
    try{owner.with_backup_files([&](const auto &){entered=true;},&operation);}
    catch(const std::system_error &){throw;}
    catch(const std::runtime_error &){refused=true;}
    check(refused&&!entered&&std::string(operation)=="pair_history");
}
}
int main(){try{
    char pattern[]="/tmp/pi-pair-owner-XXXXXX";const auto temporary=mkdtemp(pattern);check(temporary);const std::string root=temporary;
    struct Remove {std::string path;~Remove(){std::filesystem::remove_all(path);}} remove{root};
    auto owner=std::make_shared<PiPairOwner>(root+"/pairing",id('a'));check(!owner->history()->available()&&!std::filesystem::exists(root+"/pairing"));
    unsigned proofs=0;
    {
        ControllerRetirementBook book(root+"/retirement",root+"/assignments.json",id('a'),nlohmann::json::array(),{},[&](PiPairInitializationProof proof){++proofs;owner->provision(std::move(proof));});
        check(proofs==1&&owner->history()->available());
    }
    auto worker=owner->history();const auto before=worker->snapshot();const auto selected=nlohmann::json::parse(before.authority->bytes);
    check(selected["initialization"]["source"]=="controller-establishment"&&nlohmann::json::parse(before.catalog.bytes)["active"].is_null());
    {
        ControllerRetirementBook book(root+"/retirement",root+"/assignments.json",id('a'),nlohmann::json::array(),{},[&](PiPairInitializationProof proof){++proofs;owner->provision(std::move(proof));});
        check(proofs==1&&worker->snapshot().authority->signature==before.authority->signature);
    }
    check(!owner->reopen_history());worker->begin_service();worker.reset();
    // A helper between fork and exec still holds the parent's open file
    // descriptions, including the close-on-exec directory locks.
    int gate[2];check(::pipe(gate)==0);
    const auto child=::fork();
    if(!child){
        ::close(gate[1]);char byte;
        ssize_t count;
        do{count=::read(gate[0],&byte,1);}while(count<0&&errno==EINTR);
        ::_exit(count==0?0:1);
    }
    check(child>0);
    ::close(gate[0]);
    const bool reopened=owner->reopen_history();
    bool captured=false;
    try{owner->with_backup_files([&](const auto &files){captured=files.size()==4;});}
    catch(const std::exception &){captured=false;}
    ::close(gate[1]);int status{};
    pid_t waited;
    do{waited=::waitpid(child,&status,0);}while(waited<0&&errno==EINTR);
    check(waited==child&&WIFEXITED(status)&&!WEXITSTATUS(status));
    check(reopened&&captured);worker=owner->history();check(worker->available()&&worker->unclean_start());
    check(worker->begin_service());worker->finish_service();worker.reset();
    check(owner->reopen_history());worker=owner->history();check(worker->available()&&!worker->unclean_start());
    // The established source never reissues a first-use event after selector
    // loss. Opening/polling cannot turn absence into another blank scope.
    check(std::filesystem::remove(root+"/pairing/authority.json"));check(!worker->available());
    {
        ControllerRetirementBook book(root+"/retirement",root+"/assignments.json",id('a'),nlohmann::json::array(),{},[&](PiPairInitializationProof proof){++proofs;owner->provision(std::move(proof));});
        check(proofs==1&&!owner->history()->available()&&!std::filesystem::exists(root+"/pairing/authority.json"));
    }
    // Even a separate positive fixture event cannot replace the owner behind
    // a worker. Its failure does not prevent retirement-book establishment.
    {
        unsigned attempted=0;ControllerRetirementBook book(root+"/another-retirement",root+"/another-assignments.json",id('a'),nlohmann::json::array(),{},[&](PiPairInitializationProof proof){++attempted;owner->provision(std::move(proof));});
        check(attempted==1&&owner->history()==worker&&!worker->available()&&!std::filesystem::exists(root+"/pairing/authority.json"));
    }
    const auto namespace_path=root+"/pairing.ns-"+selected["namespace_id"].get<std::string>();
    check(std::filesystem::exists(namespace_path+"/authority.json")&&std::filesystem::exists(namespace_path+"/peers.json"));
    // A lost directory after selection is not an empty first-use history.
    std::filesystem::rename(root+"/pairing",root+"/displaced");
    worker.reset();check(!owner->reopen_history());
    bool omitted=false,refused=false;
    try{owner->with_backup_files([&](const auto &){omitted=true;});}
    catch(const std::system_error &){throw;}
    catch(const std::runtime_error &){refused=true;}
    check(refused&&!omitted&&!std::filesystem::exists(root+"/pairing"));
    for(bool selector:{false,true})for(bool during:{false,true})damaged_history(root,selector,during);
    std::cout<<"PASS pairing provisioning, owner isolation, inherited locks and recovery storage refusals: "<<checks<<" checks\n";
}catch(const std::exception &error){std::cerr<<error.what()<<'\n';return 1;}}
