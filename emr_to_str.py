from typing import Any, Dict, Iterator, List, Optional, Tuple, Union
import re


def _preprocess_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """ Preprocess data with unexpected content. """

    if "basic_information" not in data or not data["basic_information"]:
        data["basic_information"] = {}
    if not data["basic_information"].get("age", "") and data["basic_information"].get("nwb_age", ""):
        data["basic_information"]["age"] = 0

    items_list = []
    for field in ["fee_list", "bing_fee_list"]:
        for fee in data.get(field, []):
            res = fee.get("amt", 0)
            if res:
                try:
                    items_list.append(float(res))
                except:
                    print("wrong in _preprocess_data float({res})")
    data["basic_information"]["medfee_sumamt"] = sum(items_list)

    all_diag_code = []
    all_diag_name = []
    diag_list = data.get("diag_list", [])
    if diag_list:
        for diag in diag_list:
            diag_code = diag.get("diag_code", "")
            if not diag_code or diag_code == None:
                diag_code = ""
            diag_name = diag.get("diag_name", "")
            if not diag_name or diag_code == None:
                diag_name = ""
            all_diag_code.append(str(diag_code))
            all_diag_name.append(str(diag_name))
    else:
        data["diag_list"] = []
    data["all_diag_code"] = ", ".join(all_diag_code)
    data["all_diag_name"] = ", ".join(all_diag_name)

    all_lab_item = []
    lab_list = data.get("lab_list", [])
    if isinstance(lab_list, list):
        for lab in lab_list:
            lab_type_name = lab.get("lab_type_name", "")
            if lab_type_name is None:
                lab_type_name = ""
            exam_item_name = lab.get("exam_item_name", "")
            if exam_item_name is None:
                exam_item_name = ""
            lab_type_name += exam_item_name
            lab_item_list = lab.get("lab_item_list", [])
            if lab_item_list:
                for lab_item in lab_item_list:
                    exam_item_detl_code = str(lab_item.get("exam_item_detl_code", ""))
                    exam_item_detl_name = str(lab_item.get("exam_item_detl_name", ""))
                    exam_rslt_val = str(lab_item.get("exam_rslt_val", ""))
                    exam_rslt_dicm = str(lab_item.get("exam_rslt_dicm", ""))
                    exam_unt = str(lab_item.get("exam_unt", ""))
                    exam_rslt_abn = str(lab_item.get("exam_rslt_abn", ""))
                    if exam_item_detl_code + exam_item_detl_name:
                        if exam_rslt_val in ["", "0", "0.0", "0.00"] and exam_rslt_dicm not in ["", "0", "0.0", "0.00"]:
                            try:
                                float(exam_rslt_dicm)
                            except:
                                val = ""
                                dicm = exam_rslt_dicm
                            else:
                                val = exam_rslt_dicm
                                dicm = ""
                        else:
                            try:
                                float(exam_rslt_val)
                            except:
                                val = exam_rslt_dicm
                                dicm = exam_rslt_val
                            else:
                                val = exam_rslt_val
                                dicm = exam_rslt_dicm
                        if exam_item_detl_code and exam_item_detl_code[-1] not in "0123456789.":
                            all_lab_item.append(
                                str(lab_type_name) + exam_item_detl_name + exam_item_detl_code + " " + val + exam_unt + " " + dicm + exam_rslt_abn)
                        else:
                            all_lab_item.append(
                                str(lab_type_name) + exam_item_detl_code + exam_item_detl_name + " " + val + exam_unt + " " + dicm + exam_rslt_abn)

    data["all_lab_item"] = ", ".join(all_lab_item)

    all_exam = []
    exam_list = data.get("exam_list", [])
    if isinstance(exam_list, list):
        for exam in exam_list:
            exam_part = str(exam.get("exam_part", ""))
            exam_type_name = str(exam.get("exam_type_name", ""))
            exam_item_name = str(exam.get("exam_item_name", ""))
            exam_ccls = str(exam.get("exam_ccls", ""))
            exam_rslt_poit_flag = str(exam.get("exam_rslt_poit_flag", ""))
            exam_rslt_abn = str(exam.get("exam_rslt_abn", ""))
            all_exam.append(
                exam_part + exam_type_name + exam_item_name + exam_rslt_poit_flag + exam_rslt_abn + exam_ccls)

    data["all_exam"] = ", ".join(all_exam)

    all_order_item = []
    order_list = data.get("order_list", [])
    if isinstance(order_list, list):
        for order in order_list:
            order_name = str(order.get("order_name", ""))
            order_content = str(order.get("order_content", ""))
            drord_detl_name = str(order.get("drord_detl_name", ""))
            drug_usage_name = str(order.get("drug_usage_name", ""))
            all_order_item.append(",".join([order_name, order_content, drord_detl_name, drug_usage_name]))
    data["all_order_item"] = "；".join(all_order_item)

    data["mi_oper_list"] = []
    data["o_oper_list"] = []
    if "fact_oper_list" in data and data["fact_oper_list"] and isinstance(data["fact_oper_list"], list):
        for oper in data["fact_oper_list"]:
            if str(oper.get("oprn_oprt_type", "")) == "1":
                data["mi_oper_list"].append(oper)
            else:
                data["o_oper_list"].append(oper)
    if not data["mi_oper_list"]:
        for oper in data.get("oper_list", []):
            if str(oper.get("oprn_oprt_type", "")) == "1":
                data["mi_oper_list"].append(oper)
            else:
                data["o_oper_list"].append(oper)

    if "sstbinfo_list" in data and data["sstbinfo_list"] and isinstance(data["sstbinfo_list"], list):
        for index in range(len(data["sstbinfo_list"])):
            sstbinfo = data["sstbinfo_list"][index]
            data["sstbinfo_list"][index]["sstbinfo_content"] = "药敏记录报告 " + sstbinfo.get("germ_code",
                                                                                              "") + sstbinfo.get(
                "germ_name", "") + sstbinfo.get("sstb_code", "") + sstbinfo.get("sstb_name", "") + sstbinfo.get(
                "reta_rslt_code", "") + sstbinfo.get("reta_rslt_name", "")

    all_fee = []
    if "fee_list" in data and data["fee_list"] and isinstance(data["fee_list"], list):
        for fee in data["fee_list"]:
            if isinstance(fee, dict):
                fee_str = str(fee.get("social_three_menu_code", "")) + " " + str(fee.get("social_three_menu_name", ""))

                if fee_str not in all_fee:
                    all_fee.append(fee_str)
    if "bing_fee_list" in data and data["bing_fee_list"] and isinstance(data["bing_fee_list"], list):
        for fee in data["bing_fee_list"]:
            if isinstance(fee, dict):
                fee_str = str(fee.get("social_three_menu_code", "")) + " " + str(fee.get("social_three_menu_name", ""))

                if fee_str not in all_fee:
                    all_fee.append(fee_str)
    data["all_fee"] = all_fee

    return data


def emr_fields_preprocess(emr_fields):
    emr_fields_ = {}
    for key, value in emr_fields.items():
        if not bool(value is None):
            emr_fields_[key] = value
    return emr_fields_


def _extract_emr_fields(data: Dict[str, Any], emr_fields) -> Dict[str, str]:
    """ Flatten the EMR text related fields in the JSON data passed into. """

    emr_fields_dict = {}
    for item in emr_fields:
        if isinstance(item, str):
            subfield_data = data.get(item, None)
            if isinstance(subfield_data, list):
                emr_fields_dict[item] = subfield_data
            elif subfield_data is not None:
                emr_fields_dict[item] = [subfield_data]
        elif isinstance(item, dict):
            for key_1, key_2s in item.items():

                assert isinstance(key_2s, list)

                subfield_data = data.get(key_1, {})
                for key_2 in key_2s:
                    if isinstance(key_2, str):
                        if isinstance(subfield_data, dict):
                            if key_1 + "__" + f"{key_2}" not in emr_fields_dict:
                                emr_fields_dict[key_1 + "__" + f"{key_2}"] = []
                            emr_fields_dict[key_1 + "__" + f"{key_2}"].append(subfield_data.get(key_2, ""))


                        elif isinstance(subfield_data, list):
                            for _item in subfield_data:
                                assert isinstance(_item, dict)
                                if key_1 + "__" + f"{key_2}" not in emr_fields_dict:
                                    emr_fields_dict[key_1 + "__" + f"{key_2}"] = []
                                emr_fields_dict[key_1 + "__" + f"{key_2}"].append(_item.get(key_2, ""))
                        else:
                            emr_fields_dict[key_1] = [subfield_data]
                    else:
                        assert isinstance(key_2, dict)
                        if isinstance(subfield_data, list):
                            for _item1 in subfield_data:
                                for _key_2, _key_3s in key_2.items():
                                    assert isinstance(_key_3s, list)
                                    item_list = _item1.get(_key_2, [])
                                    if item_list:
                                        for _item2 in item_list:
                                            for key_3 in _key_3s:
                                                if _key_2 + "__" + f"{key_3}" not in emr_fields_dict:
                                                    emr_fields_dict[_key_2 + "__" + f"{key_3}"] = []
                                                emr_fields_dict[_key_2 + "__" + f"{key_3}"].append(
                                                    _item2.get(key_3, ""))
        else:
            raise TypeError("Please config `emr_fields` as requested!")

    return emr_fields_dict


def data_clean(text):
    ILLEGAL_CHARACTERS_RE = re.compile(r'[\000-\010]|[\013-\014]|[\016-\037]')
    text = ILLEGAL_CHARACTERS_RE.sub(r'', text)
    return text


def delete_spec_note(str):
    rule_content = "([。\-\_—][。\-\_—]+|\<a\>.*\<\/a\>)"
    regex_list = re.findall(rule_content, str, re.IGNORECASE)
    regex_list = list(set(regex_list))
    regex_list.sort(key=lambda i: len(i), reverse=True)
    for i in regex_list:
        if i in str:
            with open("乱码删除.txt", "a", encoding="utf-8") as f_out:
                print(i, file=f_out)
            str = str.replace(i, "")
    return str


def get_content_list(original_data: Dict[str, Any]) -> list[str]:
    data = _preprocess_data(original_data)
    data = _extract_emr_fields(data, emr_fields)
    data = emr_fields_preprocess(data)
    content_list = []
    for field_code_, v_list in data.items():
        try:
            if "__" in field_code_:
                field_type = field_code_.split("__")[0]
                field_code = field_code_.split("__")[1]
            else:
                field_type = field_code_
                field_code = field_code_
        except:
            print(field_code_)
            continue
        if field_code in field_name_maps:
            field_name = field_name_maps[field_code]
        elif field_type in field_name_maps:
            field_name = field_name_maps[field_type]
        else:
            field_name = field_code_
        for v_str in v_list:
            if v_str:
                v_str = data_clean(str(v_str))
                v_str = delete_spec_note(v_str)
                content_list.append(field_name + "：" + v_str)
    return content_list


field_name_maps = {
    "org_code": "机构代码 ",
    "org_name": "机构名称 ",
    "dept_code": "科室代码 ",
    "dept_name": "科室名称 ",
    "doctor_code": "医生代码 ",
    "doctor_name": "医生名称 ",
    "psn_no": "患者ID ",
    "psn_name": "患者名称 ",
    "pix_id": "个人信息唯一编号 患者主索引",
    "ref_id": "原始数据关联ID 原始数据关联ID",
    "p_id": "父表关联ID 系统内部关联id",
    "invoice_id": "票据唯一编码 ",
    "invoice_detail_id": "票据明细唯一编码 ",
    "invoice_num": "顺序号 ",
    "expense_type": "药品/耗材/处置标志 ",
    "drug_medicare_code": "药品医保编码/耗材编码/处置编码 ",
    "drug_medicare_name": "药品医保编码/耗材编码/处置名称 ",
    "chg_source_id": "收费来源类型 ",
    "chg_source_code": "收费来源编号 ",
    "expense_type_code": "门诊费用分类代码 ",
    "expense_type_name": "门诊费用分类名称 ",
    "chg_type_code": "收入项目编码 ",
    "chg_type_name": "收入项目名称 ",
    "chg_cat_code": "收费项目类别编码 ",
    "chg_cat_name": "收费项目类别名称 ",
    "price_chg_code": "物价收费代码 ",
    "price_chg_name": "物价收费名称 ",
    "chg_project_code": "收费项目代码 ",
    "chg_project_name": "收费项目名称 ",
    "chg_project_price": "收费项目单价 ",
    "chg_project_spec": "收费项目规格 ",
    "chg_project_num": "收费项目数量 ",
    "chg_project_unit": "收费项目单位 ",
    "chg_project_amount": "收费项目金额 ",
    "pay_type_code": "支付类型 ",
    "ind_pay": "项目自付金额 ",
    "chg_org_code": "收费机构编码 ",
    "chg_org_name": "收费机构名称 ",
    "chg_doctor_code": "收费员工号 ",
    "chg_doctor_name": "收费员姓名 ",
    "apply_dept_code": "开单科室代码 ",
    "apply_dept_name": "开单科室名称 ",
    "apply_doctor_code": "开单医生代码 ",
    "apply_doctor_name": "开单医生名称 ",
    "exec_dept_code": "执行科室代码 ",
    "exec_dept_name": "执行科室名称 ",
    "exec_doctor_code": "执行医生代码 ",
    "exec_doctor_name": "执行医生名称 ",
    "chg_date": "收费日期时间",
    "chg_return_datet": "退费日期时间",
    "create_date": "创建日期时间 ",
    "update_date": "信息更新日期时间 ",
    "region_code": "区域代码",
    "region_name": "区域名称",
    "insurance_amount": "医保金额 ",
    "social_three_menu_code": "社保三大目录统一编码 ",
    "three_menu_type": "三大目录类别 ",
    "medical_three_menu_code": "医疗机构三大目录编码 ",
    "medical_three_menu_name": "医疗机构三大目录名称 ",
    "ownpay_amount": "自费金额",
    "order_id": "医嘱号 ",
    "drord_no": "医嘱号 ",
    "hosp_appr_flag": "医院审批标志",
    "tcmdrug_used_way": "中药使用方式",
    "etip_flag": "外检标志",
    "etip_hosp_code": "外检医院编码",
    "dscg_tkdrug_flag": "出院带药标志",
    "matn_fee_flag": "生育费用标志",
    "memo": "备注 明细分割错误信息",
    "med_type": "医疗类别",
    "social_three_menu_name": "社保三大目录统一名称",
    "med_chrgitm_type": "医疗收费项目类别",
    "id": "主键 ",
    "inout_diag_type": "出入院诊断类别",
    "maindiag_flag": "主诊断标志",
    "diag_seq": "诊断序列号 ",
    "diag_time": "诊断时间",
    "wm_diag_code": "西医诊断编码 ",
    "wm_diag_name": "西医诊断名称 ",
    "tcm_dise_code": "中医病名代码 ",
    "tcm_dise_name": "中医病名 ",
    "tcmsymp_code": "中医证候代码 ",
    "tcmsymp": "中医证候 ",
    "vali_flag": "有效标志 ",
    "create_time": "创建时间",
    "update_time": "更新时间",
    "mdtrt_sn": "就医流水号 院内唯一号",
    "oprn_appy_id": "手术申请单号 ",
    "oprn_seq": "手术序列号 ",
    "blotype_abo": "ABO 血型代码 ",
    "oprn_time": "手术日期 ",
    "oprn_type_code": "手术分类代码 参照国家卫生健康委发布最新编码标准",
    "oprn_type_name": "手术分类名称 ",
    "bfpn_diag_code": "术前诊断代码 ",
    "bfpn_oprn_diag_name": "术前诊断名称 ",
    "bfpn_inhosp_ifet": "术前是否发生院内感染 ",
    "afpn_diag_code": "术后诊断代码 ",
    "afpn_diag_name": "术后诊断名称 ",
    "sinc_heal_lv": "手术切口愈合等级代码 ",
    "sinc_heal_lv_code": "手术切口愈合等级 ",
    "back_oprn": "是否重返手术（明确定义） ",
    "selv": "是否择期 ",
    "prev_abtl_medn": "是否预防使用抗菌药物 ",
    "abtl_medn_days": "预防使用抗菌药物天数 ",
    "oprn_oprt_code": "手术操作代码 ",
    "oprn_oprt_name": "手术操作名称 ",
    "oprn_lv_code": "手术级别代码 ",
    "oprn_lv_name": "手术级别名称 ",
    "anst_mtd_code": "麻醉-方法代码 ",
    "anst_mtd_name": "麻醉-方法名称 ",
    "anst_lv_code": "麻醉分级代码 ",
    "anst_lv_name": "麻醉分级名称 ",
    "exe_anst_dept_code": "麻醉执行科室代码 参照科室代码（dept）",
    "exe_anst_dept_name": "麻醉执行科室名称 ",
    "anst_efft": "麻醉效果 ",
    "oprn_begntime": "手术开始时间",
    "oprn_endtime": "手术结束时间 yyyyMMddHHmmss",
    "oprn_asps": "是否无菌手术 ",
    "oprn_asps_ifet": "无菌手术是否感染 ",
    "afpn_info": "手术后情况 ",
    "oprn_merg": "是否手术合并症 ",
    "oprn_conc": "是否手术并发症 ",
    "oprn_anst_dept_code": "手术执行科室代码 参照科室代码（dept）",
    "oprn_anst_dept_name": "手术执行科室名称 ",
    "palg_dise": "病理检查 ",
    "oth_med_dspo": "其他医学处置 ",
    "out_std_oprn_time": "是否超出标准手术时间 ",
    "oprn_oper_name": "手术者姓名 ",
    "oprn_asit_name1": "助手 I 姓名 ",
    "oprn_asit_name2": "助手Ⅱ姓名 ",
    "anst_dr_name": "麻醉医师姓名 ",
    "anst_asa_lv_code": "麻醉 ASA 分级代码 参照国家卫生健康委下发的麻醉 ASA 分级代码",
    "anst_asa_lv_name": "麻醉 ASA 分级名称 ",
    "anst_medn_code": "麻醉药物代码 参照国家卫生健康委下发的麻醉药物代码",
    "anst_medn_name": "麻醉药物名称 ",
    "anst_medn_dos": "麻醉药物剂量 ",
    "anst_dosunt": "计量单位 ",
    "anst_begntime": "麻醉开始时间",
    "anst_endtime": "麻醉结束时间",
    "anst_merg_symp_code": "麻醉合并症代码",
    "anst_merg_symp": "麻醉合并症名称",
    "anst_merg_symp_dscr": "麻醉合并症描述",
    "pacu_begntime": "入复苏室时间 ",
    "pacu_endtime": "出复苏室时间 ",
    "oprn_selv": "是否择期手术 ",
    "canc_oprn": "是否择取消手术",
    "setl_list_id": "清单流水号 ",
    "inpatient_id": "住院流水号 ",
    "inpatient_num": "住院次数 ",
    "hi_setl_lv": "医保结算等级 ",
    "hi_no": "医保编号 参保人在医保系统中的唯一身份代码",
    "medcasno": "病案号 ",
    "dcla_time": "申报时间 结算清单上报时间",
    "setl_id": "结算 ID",
    "mdtrt_id": "就诊 ID ",
    "psn_cert_type": "人员证件类型 ",
    "patn_cert_type": "患者证件类别 ",
    "certno": "居民身份证号 ",
    "ntly_code": "国籍代码 ",
    "ntly": "国籍 ",
    "nwb_age": "（年龄不足 1 周岁）年龄 小于 1 岁时必填,单位天",
    "gend": "性别 ",
    "naty_code": "民族编码 ",
    "naty": "民族代码 ",
    "brdy": "出生日期 ",
    "br_province": "出生地址-省（自治区、直辖市） ",
    "br_city": "出生地址-市（地区、州） ",
    "br_county": "出生地址-县（区） ",
    "age_unit": "年龄单位 ",
    "age": "年龄 ",
    "insutype": "险种类型",
    "psn_type": "人员类别",
    "cvlserv_flag": "公务员标志",
    "flxempe_flag": "灵活就业标志 ",
    "nwb_flag": "新生儿标志 ",
    "insu_optins": "参保机构医保区划 ",
    "prfs": "职业类别代码 ",
    "curr_addr": "现住址 ",
    "curr_addr_province": "现住址-省（自治区、直辖市） ",
    "curr_addr_city": "现住址-市（地区、州） ",
    "curr_addr_county": "现住址-县（区） ",
    "curr_addr_town": "现住址-乡（镇、街道办事处） ",
    "curr_addr_village": "现住址-村（街、路、弄等） ",
    "curr_addr_door": "现住址-门牌号码 ",
    "curr_addr_detail": "现住址-详细地址 ",
    "curr_addr_tel": "现住址电话 ",
    "curr_postcode": "现住址邮政编码 ",
    "native_addr_province": "籍贯-省（自治区、直辖市） ",
    "native_addr_city": "籍贯-市（地区、州） ",
    "regi_addr_province": "户口地址-省（自治区、直辖市） ",
    "regi_addr_city": "户口地址-市（地区 、州） ",
    "regi_addr_county": "户口地址-县（区） ",
    "regi_addr_town": "户口地址-乡（镇 、街道办事处） ",
    "regi_addr_village": "户口地址-村（街、路、弄等） ",
    "regi_addr_door": "户口地址-门牌号码 ",
    "regi_addr_detail": "户口地址-详细地址 ",
    "regi_postcode": "户口地址邮政编码 ",
    "emp_name": "单位名称",
    "emp_addr": "单位地址 ",
    "emp_addr_province": "工作单位地址-省（自治区、直辖市） ",
    "emp_addr_city": "工作单位地址 -市（地区、州）） ",
    "emp_addr_county": "工作单位地址-县 （区） ",
    "emp_addr_town": "工作单位地址-乡（镇、街道办事处） ",
    "emp_addr_village": "工作单位地址-村（街、路、弄等） ",
    "emp_addr_door": "工作单位地址-门牌号码 ",
    "emp_addr_detail": "工作单位地址-详细地址 ",
    "emp_postcode": "工作单位地址邮政编码 ",
    "emp_tel": "单位电话 ",
    "poscode": "邮编 ",
    "coner_name": "联系人姓名 ",
    "patn_rlts": "与患者关系 ",
    "coner_addr": "联系人地址 ",
    "coner_addr_province": "联系人地址-省（自治区、直辖市） ",
    "coner_addr_city": "联系人地址-市（地区、州）） ",
    "coner_addr_county": "联系人地址-县 （区） ",
    "coner_addr_town": "联系人地址-乡（镇、街道办事处） ",
    "coner_addr_village": "联系人地址-村（街、路、弄等） ",
    "coner_addr_door": "联系人地址-门牌号码 ",
    "coner_addr_detail": "患者地址-详细地址 ",
    "coner_postcode": "联系人地址邮政编码 ",
    "coner_tel": "联系人电话 ",
    "hi_type": "医保类型 ",
    "insuplc": "参保地 ",
    "sp_psn_type": "特殊人员类型 ",
    "nwb_adm_type": "新生儿入院类型 ",
    "nwb_bir_wt": "新生儿出生体重 精确到 10 克(g)",
    "nwb_adm_wt": "新生儿入院体重 精确到 10 克(g)",
    "opsp_diag_caty": "门诊慢特病诊断科别 ",
    "opsp_mdtrt_date": "门诊慢特病就诊日期 ",
    "visit_time": "就诊日期 ",
    "ipt_med_type": "住院医疗类型 ",
    "adm_way": "入病房方式 ",
    "trt_type": "治疗类别 ",
    "adm_desc": "入院病情描述 ",
    "adm_time": "入院时间 ",
    "adm_caty_code": "入院科别代码 ",
    "adm_caty": "入院科别 参照科室代码（dept）",
    "adm_dia_code": "入院疾病诊断编码 ",
    "adm_dia_name": "入院疾病诊断名称 ",
    "refldept_dept": "转科科别 参照科室代码（dept）,如果超过一次以上的转科,用“→”转接表示",
    "dscg_time": "出院时间 ",
    "dscg_caty_code": "出院科别代码 ",
    "dscg_caty": "出院科别 参照科室代码（dept）",
    "dscg_room_num": "出院病房号 ",
    "dscg_main_dia_code": "出院主要疾病诊断编码 ",
    "dscg_main_dia_name": "出院主要疾病诊断名称 ",
    "act_ipt_days": "实际住院天数 ",
    "otp_wm_dise": "门（急）诊西医诊断 ",
    "wm_dise_code": "西医诊断疾病代码 ",
    "wm_dise_name": "西医诊断疾病名称 ",
    "otp_tcm_dise": "门（急）诊中医诊断 ",
    "dscg_dise_code": "出院诊断疾病编码 ",
    "dscg_dise_name": "出院诊断疾病名称 ",
    "pathology_dise_name": "病理诊断疾病名称 ",
    "diag_dept": "诊断科别 ",
    "diag_code_cnt": "诊断代码计数 ",
    "oprn_oprt_code_cnt": "手术操作代码计数 ",
    "vent_used_dura": "呼吸机使用时长 格式：天数/小时数/分钟数",
    "vent_usd_time_by_day": "呼吸机使用天数 ",
    "vent_usd_time_by_hour": "呼吸机使用小时数 ",
    "vent_usd_time_by_minute": "呼吸机使用分钟数 ",
    "pwcry_bfadm_coma_dura": "颅脑损伤患者入院前昏迷时长 格式：天数/小时数/分钟数",
    "pwcry_bfadm_by_day": "颅脑损伤患者入院前昏迷天数 ",
    "pwcry_bfadm_by_hour": "颅脑损伤患者入院前昏迷小时数 ",
    "pwcry_bfadm_by_minute": "颅脑损伤患者入院前昏迷分钟数 ",
    "pwcry_afadm_coma_dura": "颅脑损伤患者入院后昏迷时长 格式：天数/小时数/分钟数",
    "pwcry_afadm_by_day": "颅脑损伤患者入院后昏迷天数 ",
    "pwcry_afadm_by_hour": "颅脑损伤患者入院后昏迷小时数 ",
    "pwcry_afadm_by_minute": "颅脑损伤患者入院后昏迷分钟数 ",
    "bld_abo_name": "ABO血型名称 ",
    "bld_rh_name": "Rh血型名称 ",
    "bld_cat": "输血品种 ",
    "bld_amt": "输血量 ",
    "bld_unt": "输血计量单位 ",
    "spga_nurscare_days": "特级护理天数 ",
    "lv1_nurscare_days": "一级护理天数 ",
    "scd_nurscare_days": "二级护理天数 ",
    "lv3_nurscare_days": "三级护理天数 ",
    "dscg_way": "离院方式 ",
    "acp_medins_name": "拟接收机构名称 ",
    "acp_optins_code": "拟接收机构代码",
    "bill_code": "票据代码 ",
    "bill_no": "票据号码 ",
    "biz_sn": "业务流水号 业务流水号",
    "days_rinp_flag_31": "出院 31 天内再住院计划标志 ",
    "days_rinp_pup_31": "出院 31 天内再住院目的 ",
    "chfpdr_name": "主诊医师姓名 ",
    "chfpdr_code": "主诊医师代码 ",
    "setl_begn_date": "结算开始日期 ",
    "setl_end_date": "结算结束日期 ",
    "psn_selfpay": "个人自付 ",
    "psn_ownpay": "个人自费 ",
    "pay_loc": "支付地点类别 ",
    "fixmedins_code": "定点医药机构编号",
    "fixmedins_name": "定点医药机构名称",
    "hosp_lv": "医院等级",
    "fixmedins_poolarea": "定点归属机构 ",
    "lmtpric_hosp_lv": "限价医院等级 ",
    "dedc_hosp_lv": "起付线医院等级 ",
    "begndate": "开始日期",
    "enddate": "结束日期",
    "setl_time": "结算时间",
    "mdtrt_cert_type": "就诊凭证类型 ",
    "clr_type": "清算类别",
    "clr_way": "清算方式",
    "clr_optins": "清算经办机构 ",
    "medfee_sumamt": "医疗费总额",
    "fulamt_ownpay_amt": "全自费金额",
    "overlmt_selfpay": "超限价自费费用",
    "preselfpay_amt": "先行自付金额",
    "inscp_scp_amt": "符合政策范围金额",
    "act_pay_dedc": "实际支付起付线",
    "hifp_pay": "基本医疗保统筹基金支出",
    "pool_prop_selfpay": "基本医疗保险统筹基金支付比例 ",
    "cvlserv_pay": "公务员医疗补助资金支出",
    "retired_charge": "离休人员医疗保障基金支付金额 ",
    "hifes_pay": "企业补充医疗保险基金支出",
    "large_amount_medical_insurance_payment": "大额补充医疗保险支付 ",
    "hifmi_pay": "居民大病保险资金支出",
    "hifob_pay": "职工大额医疗费用补助基金支出",
    "maf_pay": "医疗救助基金支出",
    "disease_charge": "按病种结算的费用 ",
    "oth_pay": "其他支出 ",
    "fund_pay_sumamt": "基金支付总额",
    "psn_part_amt": "个人负担总金额",
    "psn_pay": "个人支付金额",
    "acct_pay": "个人账户支出",
    "cash_payamt": "现金支付金额",
    "hosp_part_amt": "医院负担金额",
    "balc": "余额 ",
    "acct_mulaid_pay": "个人账户共济支付金额 ",
    "psn_cashpay": "个人现金支付 ",
    "hi_paymtd": "医保支付方式 ",
    "hsorg": "医保机构 ",
    "hsorg_opter": "医保机构经办人 ",
    "medins_fill_dept": "医疗机构填报部门 ",
    "medins_fill_psn": "医疗机构填报人 ",
    "medins_setl_id": "医药机构结算ID 存放发送方报文 ID",
    "setl_type": "主要结算方式 ",
    "refd_setl_flag": "退费结算标志 ",
    "year": "年度 ",
    "dise_codg": "病种编码",
    "dise_name": "病种名称",
    "invono": "发票号 ",
    "opter_id": "经办人 ID ",
    "opter_name": "经办人姓名 ",
    "opt_time": "经办时间",
    "marital_name": "婚姻状况名称 ",
    "career_type_name": "职业类别名称 ",
    "medical_pay_name": "医疗费用支付方式名称 ",
    "clinic_path_name": "临床路径管理名称 ",
    "qc_flag": "0是初始状态,1是质检成功,-1质检失败 ",
    "all_error_count": "错误总数 ",
    "mi_grade": "病历等级 ",
    "mi_score": "病历得分 ",
    "qc_in_fee_flag": "0是初始状态,1是质检成功,-1质检失败 ",
    "qc_out_fee_flag": "0是初始状态,1是质检成功,-1质检失败 ",
    "feedetl_sn": "费用明细流水号",
    "details_id": "费用明细 ",
    "details_date": "费用明细日期 ",
    "statement_id": "所属结算单 ",
    "invoice_type": "医疗发票项目类别 ",
    "insurance_charge": "医保内金额 ",
    "det_item_fee_sumamt": "明细项目费用总额",
    "cnt": "数量",
    "pric": "单价",
    "dosage": "剂型 ",
    "price_unit": "项目计价单位 ",
    "drug_ways": "用药途径 ",
    "drug_freq": "用药频次 ",
    "consumption": "用量 ",
    "dosage_unit": "药品剂量单位 ",
    "drug_days": "用药天数 ",
    "dosage_days": "药量天数 ",
    "spec": "规格 ",
    "prescription_dept_code": "处方科室编码 ",
    "prescription_dept_name": "处方科室名称 ",
    "prescription_doctor_code": "处方医生编码 ",
    "prescription_doctor_name": "处方医生姓名 ",
    "pric_uplmt_amt": "定价上限金额",
    "selfpay_prop": "自付比例",
    "overlmt_amt": "超限价金额",
    "chrgitm_lv": "收费项目等级",
    "bas_medn_flag": "基本药物标志 ",
    "hi_nego_drug_flag": "医保谈判药品标志",
    "chld_medc_flag": "儿童用药标志",
    "list_sp_item_flag": "目录特项标志 特检特治项目或特殊药品",
    "drt_reim_flag": "直报标志 ",
    "fund_pay_type": "基金支付类型 ",
    "crt_payb_lmt_amt": "本次可支付限额金额 ",
    "fund_payamt": "基金支付金额 ",
    "fund_pay_type_name": "基金支付类型名称 ",
    "setl_proc_info": "结算过程信息 ",
    "med_chrgitm": "医疗收费项目 参照医疗收费项目类别",
    "amt": "金额 ",
    "claa_sumfee": "甲类费用合计 ",
    "clab_amt": "乙类金额 ",
    "oth_amt": "其他金额 ",
    "acord_dept_codg": "受单科室编码",
    "acord_dept_name": "受单科室名称",
    "orders_dr_code": "受单医生编码",
    "orders_dr_name": "受单医生姓名",
    "medical_type": "诊疗类型 1-西医、2-中医",
    "diag_type": "诊断类别编码",
    "diag_code": "诊断代码 ",
    "diag_name": "诊断名称 ",
    "adm_cond_type": "入院病情类型 ",
    "sort_index": "序号 ",
    "oprn_oprt_type": "手术操作类别 1-主要手术，2-其他手术",
    "oprn_oprt_date": "手术操作时间 ",
    "anst_way": "麻醉方式 参照麻醉-方法代码",
    "oper_dr_name": "术者医师姓名 ",
    "oper_dr_code": "术者医师代码 ",
    "anst_dr_code": "麻醉医师代码 ",
    "oper_flag": "是否为手术。1：手术，0：操作。手术操作编码00开头的是操作和介入，其他的编到 87-99",
    "palg_no": "病理号",
    "ipt_no": "住院号",
    "adm_date": "入院日期时间 ",
    "dscg_date": "出院日期 ",
    "mdtrtsn": "住院号 ",
    "name": "姓名 ",
    "adm_rec_no": "入院记录流水号 ",
    "wardarea_name": "病区名称 ",
    "bedno": "病床号 ",
    "illhis_stte_name": "病史陈述者姓名 ",
    "illhis_stte_rltl": "陈述者与患者关系代码 ",
    "stte_rele": "陈述内容是否可靠标识 ",
    "chfcomp": "主诉 ",
    "dise_now": "现病史 ",
    "hlcon": "健康状况 ",
    "dise_his": "疾病史/既往史 ",
    "ifet": "患者传染性标志 ",
    "ifet_his": "传染病史 ",
    "prev_vcnt": "预防接种史 ",
    "oprn_his": "手术史 ",
    "bld_his": "输血史 ",
    "algs_his": "过敏史 ",
    "psn_his": "个人史 ",
    "mrg_his": "婚育史 ",
    "mena_his": "月经史 ",
    "fmhis": "家族史 ",
    "physexm_tprt": "体格检查--体温（℃） ",
    "physexm_pule": "体格检查 -- 脉率（次 /mi 数字） ",
    "physexm_vent_frqu": "体格检查--呼吸频率 ",
    "physexm_systolic_pre": "体格检查 -- 收缩压（mmHg） ",
    "physexm_dstl_pre": "体格检查 -- 舒张压（mmHg） ",
    "physexm_height": "体格检查--身高（cm） ",
    "physexm_wt": "体格检查--体重（kg） ",
    "physexm_ordn_stas": "体格检查 -- 一般状况 检查结果 ",
    "physexm_skin_musl": "体格检查 -- 皮肤和黏膜检查结果 ",
    "physexm_spef_lymph": "体格检查 -- 全身浅表淋巴结检查结果 ",
    "physexm_head": "体格检查 -- 头部及其器官检查结果 ",
    "physexm_neck": "体格检查 -- 颈部检查结果 ",
    "physexm_chst": "体格检查 -- 胸部检查结果 ",
    "physexm_abd": "体格检查 -- 腹部检查结果 ",
    "physexm_finger_exam": "体格检查 -- 肛门指诊检查结果描述 ",
    "physexm_genital_area": "体格检查 -- 外生殖器检查结果 ",
    "physexm_spin": "体格检查 -- 脊柱检查结果 ",
    "physexm_all_fors": "体格检查 -- 四肢检查结果 ",
    "nersys": "体格检查 -- 神经系统检查结果 ",
    "spcy_info": "专科情况 ",
    "asst_exam_rslt": "辅助检查结果描述 ",
    "tcm4d_rslt": "中医“四诊”观察结果 ",
    "syddclft": "辨证分型代码 ",
    "syddclft_name": "辩证分型名称 ",
    "prnp_trt": "治则治法 ",
    "rec_doc_code": "接诊医生编号 ",
    "rec_doc_name": "接诊医生姓名 ",
    "ipdr_code": "住院医师编号 ",
    "ipdr_name": "住院医师姓名 ",
    "chfdr_code": "主任医师编号 ",
    "chfdr_name": "主任医师姓名 ",
    "main_symp": "主要症状 ",
    "adm_rea": "入院原因 ",
    "apgr": "评分值(Apgar) ",
    "diet_info": "饮食情况 ",
    "growth_deg": "发育程度 ",
    "mtl_stas_norm": "精神状态正常标志 ",
    "slep_info": "睡眠状况 ",
    "sp_info": "特殊情况 ",
    "mind_info": "心理状态 ",
    "nurt": "营养状态 ",
    "self_ablt": "自理能力 ",
    "nurscare_obsv_item_name": "护理观察项目名称 ",
    "nurscare_obsv_rslt": "护理观察结果 ",
    "smoke": "吸烟标志 ",
    "stop_smok_days": "停止吸烟天数 ",
    "smok_info": "吸烟状况 ",
    "smok_day": "日吸烟量（支） ",
    "drnk": "饮酒标志 ",
    "drnk_frqu": "饮酒频率 ",
    "drnk_day": "日饮酒量（mL） ",
    "eval_time": "评估日期时间 ",
    "resp_nurs_name": "责任护士姓名 ",
    "diagnosis_flag": "中医/西医诊断标志 ",
    "first_disease_code": "初步诊断-西医诊断编码 ",
    "first_disease_name": "初步诊断-西医诊断名称 ",
    "first_cm_mdis_code": "初步诊断-中医病名代码 ",
    "first_cm_mdis_name": "初步诊断-中医病名名称 ",
    "proven_disease_code": "确定诊断-西医诊断编码 ",
    "proven_disease_name": "确定诊断-西医诊断名称 ",
    "proven_cm_mdis_code": "确定诊断-中医病名代码 ",
    "proven_cm_mdis_name": "确定诊断-中医病名名称 ",
    "in_charge_doc_no": "主治医师工号 ",
    "in_charge_doc_name": "主治医师签名 ",
    "proven_datetime": "确诊日期时间 ",
    "revise_disease_code": "修正诊断-西医诊断编码 ",
    "revise_disease_name": "修正诊断-西医诊断名称 ",
    "revise_md_dis_code": "修正诊断-中医病名代码 ",
    "revise_md_dis_name": "修正诊断-中医病名名称 ",
    "revise_doc_no": "修正医师工号 ",
    "revise_doc_name": "修正医师姓名 ",
    "revise_datetime": "修正诊断日期时间 ",
    "recorder_no": "记录人工号 ",
    "recorder_name": "记录人姓名 ",
    "record_date": "记录日期时间 ",
    "trust_flag": "陈述内容可靠标志(弃用) ",
    "teller_relationship_name": "陈述者与患者的关系名称 (弃用)",
    "allergic_mk": "有无过敏标志 ",
    "check_body": "体格检查记录 ",
    "check_special": "专科检查情况 ",
    "exam_result": "辅助检查结果描述 ",
    "adm_dept_code": "入院科室编码 ",
    "adm_dept_name": "入院科室名称 ",
    "adm_diagnosis": "入院诊断 ",
    "main_symptoms_code": "主要症状代码组合 ",
    "adm_type_code": "入院记录类型代码 ",
    "adm_source_code": "入院途径代码 ",
    "death_date": "死亡时间 ",
    "adm_room": "入院病房号 ",
    "adm_ward": "入院病区编号 ",
    "naty_name": "民族名称 ",
    "mrg_stas": "婚姻状况代码 ",
    "mrg_stas_name": "婚姻状况名称 ",
    "prfs_name": "职业类别名称 ",
    "psn_tel": "患者电话号码 ",
    "adm_org_code": "医疗机构编码 ",
    "adm_org_name": "医疗机构名称 ",
    "ehr_id": "城乡居民健康档案编号 ",
    "medical_card_code": "就医卡证类别代码 ",
    "medical_card_name": "就医卡证类别名称 ",
    "medical_card": "其他就医卡证号码 ",
    "age_uint": "年龄单位 ",
    "gend_name": "性别名称",
    "adm_diagnosis_code": "入院诊断编码",
    "notes_id": "日常病程单号 ",
    "checking_record": "病程记录 ",
    "record_type": "记录类型 ",
    "record_doctor": "医师签名 ",
    "rcd_time": "记录日期时间",
    "cas_ftur": "病例特点 ",
    "dise_evid": "诊断依据 ",
    "prel_wm_diag_code": "初步诊断-西医诊断编码 ",
    "prel_wm_dise_name": "初步诊断-西医诊断名称 ",
    "prel_tcm_diag_code": "初步诊断-中医病名代码 ",
    "prel_tcm_dise_name": "初步诊断-中医病名 ",
    "prel_tcmsymp_code": "初步诊断-中医证候代码 ",
    "prel_tcmsymp": "初步诊断-中医证候 ",
    "finl_wm_diag_code": "鉴别诊断-西医诊断编码 ",
    "finl_wm_diag_name": "鉴别诊断-西医诊断名称 ",
    "finl_tcm_dise_code": "鉴别诊断-中医病名代码 ",
    "finl_tcm_dise_name": "鉴别诊断-中医病名 ",
    "finl_tcmsymp_code": "鉴别诊断-中医证候代码 ",
    "finl_tcmsymp": "鉴别诊断-中医证候 ",
    "dise_plan": "诊疗计划 ",
    "prnt_doc_name": "上级医师姓名 ",
    "adm_diag_dscr": "入院诊断描述 ",
    "dscg_dise_dscr": "出院诊断 ",
    "adm_info": "入院情况 ",
    "trt_proc_rslt_dscr": "诊治经过及结果（含手术日期名称及结果） ",
    "dscg_info": "出院情况（含治疗效果） 描述",
    "dscg_drord": "出院医嘱 ",
    "caty": "科别 ",
    "rec_doc": "记录医师 ",
    "main_drug_name": "主要药品名称 ",
    "oth_imp_info": "其他重要信息 ",
    "patient_id_number": "居民身份证号 ",
    "pat_name": "患者姓名 ",
    "gend_code": "患者性别 ",
    "marital_code": "婚姻状况代码 ",
    "career_type_code": "职业类别代码 ",
    "telephone": "患者电话号码 ",
    "contact_tel": "联系人电话 ",
    "adm_ward_num": "入院病区编号 ",
    "adm_ward_name": "入院病区名称 ",
    "adm_room_num": "入院病房号 ",
    "adm_bed_num": "入院病床号 ",
    "mr_id": "病案号 ",
    "dscg_dept_code": "出院科室编码 ",
    "dscg_dept_name": "出院科室名称 ",
    "dscg_ward_num": "出院病区编号 ",
    "dscg_ward_name": "出院病区名称 ",
    "dscg_bed_num": "出院病床号 ",
    "dscg_way_code": "离院方式代码 ",
    "dscg_way_ds": "离院方式描述 ",
    "hospital_day": "实际住院天数 ",
    "adm_disease_code": "入院诊断编码 ",
    "adm_disease_name": "入院诊断名称 ",
    "adm_syndrome_code": "入院诊断辨证分型代码 ",
    "adm_syndrome_name": "入院诊断辩证分型名称 ",
    "cm_treatment": "中医治则治法 ",
    "treatment_process": "诊疗经过 ",
    "treat_outcome_code": "治疗结果代码 ",
    "treat_outcome_name": "治疗结果描述 ",
    "dscg_flag": "中医/西医诊断标志 ",
    "dscg_disease_code": "出院诊断-西医诊断编码 ",
    "dscg_disease_name": "出院诊断-西医诊断名称 ",
    "dscg_cm_mdis_code": "出院诊断-中医病名代码 ",
    "dscg_cm_mdis_name": "出院诊断-中医病名名称 ",
    "dscg_symptom_ds": "出院时症状与体征描述 ",
    "tcm_observe_ds": "中医“四诊”观察结果描述 ",
    "pos_aux_examin": "阳性辅助检查结果 ",
    "outcome_code": "出院转归代码 ",
    "incision_heal_code": "切口愈合情况代码 ",
    "incision_heal_name": "切口愈合情况名称 ",
    "incision_heal_level_code": "切口愈合等级代码 ",
    "incision_heal_level_name": "切口愈合等级名称 ",
    "dscg_advice_ds": "出院医嘱描述 ",
    "superior_doc_sign": "上级医师签名 ",
    "director_doc_sign": "主任医师签名 ",
    "adm_dise": "入院诊断编码 ",
    "trt_proc_dscr": "诊疗过程描述 ",
    "die_time": "死亡时间 ",
    "die_drt_rea": "直接死亡原因名称 ",
    "die_drt_rea_code": "直接死亡原因编码 ",
    "die_dise_name": "死亡诊断名称 ",
    "die_diag_code": "死亡诊断编码 ",
    "agre_corp_dset": "家属是否同意尸体解剖标志 ",
    "sign_time": "签字日期时间 ",
    "record_id": "日常病程单号 ",
    "die_dise": "死亡诊断 ",
    "rescue_process": "抢救过程 ",
    "discussed_date": "讨论时间 ",
    "discussed_place": "讨论地点 ",
    "host": "主持人 ",
    "host_summary": "主持人小结 ",
    "participant": "参加人员 ",
    "summary": "病历摘要 ",
    "suggestion": "具体讨论意见 ",
    "first_note_id": "首次病程单号 ",
    "physexm": "体格检查记录 ",
    "discussion_suspected_diagnosis": "拟诊讨论 ",
    "cond_chg": "病情变化情况 ",
    "resc_mes": "抢救措施 ",
    "oprn_oper_part": "手术操作部位 ",
    "itvt_name": "介入物名称 ",
    "oprt_mtd": "操作方法 ",
    "oprt_cnt": "操作次数 ",
    "resc_begntime": "抢救开始日期时间 ",
    "resc_endtime": "抢救结束日期时间 ",
    "dise_item_name": "检查/检验项目名称 ",
    "dise_ccls": "检查/检验结果 ",
    "dise_ccls_qunt": "检查/检验定量结果 ",
    "dise_ccls_code": "检查/检验结果代码 ",
    "mnan": "注意事项 ",
    "resc_psn_list": "参加抢救人员名单 ",
    "proftechttl_code": "专业技术职务类别代码 ",
    "rescue_id": "抢救记录单号 ",
    "op_em_flag": "门诊/急诊/住院/体检标志 ",
    "op_em_id": "门诊/急诊/住院/体检流水号 ",
    "vital_sign": "生命体征 ",
    "resc_process": "抢救经过 ",
    "disease_code": "疾病诊断编码 ",
    "disease_name": "疾病诊断名称 ",
    "if_success": "抢救是否成功 ",
    "death_datetime": "死亡日期时间 ",
    "resc_org_code": "抢救机构编码 ",
    "resc_org_name": "抢救机构名称 ",
    "resc_dept_code": "抢救科室编码 ",
    "resc_dept_name": "抢救科室名称 ",
    "ipt_bedno": "住院床号 ",
    "isu_dept_code": "下达科室代码 参照科室代码（dept）",
    "drord_isu_no": "医嘱下达时间 ",
    "exe_dept_code": "执行科室代码 参照科室代码（dept）",
    "exedept_name": "执行科室名称 ",
    "drord_chker_name": "医嘱审核人姓名 ",
    "drord_ptr_name": "医嘱执行人姓名 ",
    "drord_grpno": "医嘱组号 ",
    "drord_type": "医嘱类别 ",
    "drord_item_type": "医嘱项目分类代码 ",
    "drord_item_name": "医嘱项目分类名称 ",
    "drord_detl_code": "医嘱明细代码 院内医嘱明细编码",
    "drord_detl_name": "医嘱明细名称 院内医嘱明细名称",
    "medn_type_code": "药物类型代码 ",
    "medn_type_name": "药物类型名称 ",
    "drug_dosform": "药品剂型",
    "drug_dosform_name": "药品剂型名称 ",
    "drug_spec": "药品规格 ",
    "dismed_cnt": "发药数量 ",
    "dismed_cnt_unt": "发药数量单位 ",
    "medn_use_frqu": "药物使用-频率 ",
    "medn_used_dosunt": "药物使用-剂量单位 ",
    "drug_used_sdose": "药物使用-次剂量 ",
    "drug_used_idose": "药物使用-总剂量 ",
    "drug_used_way_code": "药物使用-途径代码 ",
    "drug_used_way": "药物使用-途径 ",
    "medc_days": "用药天数 ",
    "medc_begntime": "用药开始时间 ",
    "medc_endtime": "用药停止时间 ",
    "skintst_dicm": "皮试判别 ",
    "tcmherb_foote": "草药脚注 ",
    "drord_endtime": "医嘱结束时间 ",
    "ipt_dept_code": "住院科室代码 参照科室代码",
    "medins_orgcode": "医疗机构组织机构代码 ",
    "unif_purc_drug_flag": "统一采购药品标志 ",
    "drug_mgt_plaf_code": "药品管理平台代码 ",
    "drug_purc_code": "药品采购代码 ",
    "order_seq": "唯一标志一条医嘱 ",
    "order_sec_seq": "医嘱顺序 ",
    "order_content": "医嘱内容 ",
    "clinical_path_way": "临床路径 ",
    "perm_time_nurs": "护士执行时间 ",
    "order_state": "医嘱状态(1=录入，2=确认，3=执行，4=停止)",
    "freq_space": "频次间隔 ",
    "freq_sqace_unit": "间隔单位 ",
    "perm_dept": "执行科室 ",
    "order_message": "医嘱说明 ",
    "proofread_date": "校对时间 ",
    "advice_detail_code": "项目编码 ",
    "advice_detail_name": "项目名称 ",
    "project_other_name": "项目别名 ",
    "project_brand_name": "项目商标名 ",
    "project_type": "项目类别 ",
    "project_spec": "项目规格 ",
    "out_price": "项目销价 ",
    "num": "项目使用数量 ",
    "project_model": "项目型号 ",
    "project_unit": "项目计量单位 ",
    "drug_form_code": "药物剂型代码 ",
    "drug_form_name": "药物剂型名称 ",
    "drug_usage_code": "药物使用途径代码 ",
    "drug_usage_name": "药物使用途径名称 ",
    "drug_singledose": "药物使用次剂量 ",
    "drug_unit": "药物使用剂量单位 ",
    "drug_frequency_code": "药物使用频次代码 ",
    "drug_frequency_name": "药物使用频次名称 ",
    "project_company": "项目生产厂商 ",
    "registration_num": "项目注册证号 ",
    "batch_num": "项目生产批号 ",
    "project_deadline": "项目有效期至 ",
    "expense_level": "报销等级 ",
    "review_doctor_code": "医嘱审核者工号 ",
    "review_doctor_name": "医嘱审核者姓名 ",
    "advice_review_date": "医嘱审核日期时间 ",
    "check_nurse_name": "医嘱核对护士姓名 ",
    "check_date": "医嘱核对日期时间 ",
    "exe_date": "医嘱开始执行时间 ",
    "exe_dept_name": "医嘱执行科室名称 ",
    "exe_doctor_code": "医嘱执行者工号 ",
    "exe_doctor_name": "医嘱执行者姓名 ",
    "stop_date": "医嘱停止日期时间 ",
    "stop_doctor_code": "医嘱停止者工号 ",
    "stop_doctor_name": "医嘱停止者姓名 ",
    "stop_review_doctor_code": "医嘱停止核对者工号 ",
    "stop_review_doctor_name": "医嘱停止核对者姓名 ",
    "stop_review_date": "医嘱停止核对日期时间 ",
    "cancel_doctor_code": "医嘱取消者工号 ",
    "cancel_doctor_name": "医嘱取消者姓名 ",
    "cancel_date": "医嘱取消日期时间 ",
    "remark": "备注 ",
    "order_name": "医嘱名称",
    "start_doctor_code": "开医嘱医生代码",
    "start_doctor_name": "开医嘱医生名称",
    "order_type_code": "医嘱类别编码 1=临时医嘱, 2,长期医嘱 3,备用医嘱",
    "order_type_name": "医嘱类别名称 1=临时医嘱, 2,长期医嘱 3,备用医嘱",
    "appy_no": "申请单号 ",
    "appy_doc_name": "申请单据名称 ",
    "rpotc_no": "报告单号 ",
    "rpotc_type_code": "报告单类别代码 ",
    "exam_rpotc_name": "检查报告单名称 ",
    "exam_date": "检查日期 ",
    "rpt_date": "报告日期 ",
    "cma_date": "送检日期 ",
    "sapl_date": "采样日期 ",
    "spcm_no": "标本号 ",
    "spcm_name": "标本名称 ",
    "exam_type_code": "检查类别代码 ",
    "exam_item_code": "检验 - 项目代码 ",
    "exam_type_name": "检查-类别名称",
    "exam_item_name": "检验 - 项目名称 ",
    "inhosp_exam_item_code": "院内检验-项目代码 ",
    "inhosp_exam_item_name": "院内检验-项目名称 ",
    "exam_part": "检查部位 ",
    "exam_rslt_poit_flag": "检查结果阳性标志 ",
    "exam_rslt_abn": "检查 / 检验结果异常标识 ",
    "exam_ccls": "检查结论 ",
    "appy_org_name": "申请机构名称 ",
    "appy_dept_code": "申请科室代码 参照科室代码（dept）",
    "exam_dept_code": "检查科室代码 参照科室代码（dept）",
    "ipt_dept_name": "住院科室名称 ",
    "chk_id": "检查号 ",
    "app_id": "申请单号 ",
    "hos_id": "本次住院标识 ",
    "chk_childtype": "检查小类 ",
    "chk_param_name": "费用类型 ",
    "specimen_in_date": "采样接收时间 ",
    "chk_findings": "检查所见 ",
    "clinic_diag": "临床诊断 ",
    "other_diag": "其他诊断 ",
    "chk_ways": "检查方式 ",
    "chk_grp": "检查组 ",
    "chk_tools": "检查工具 ",
    "perm_dept_code": "执行来源 ",
    "pat_resource": "患者来源 ",
    "frg_medical_unit": "当病人为外来时,使用此字段表示病人所在医院或医疗机构名称。",
    "app_date": "申请时间 ",
    "app_doctor_code": "申请医生ID ",
    "app_doctor_name": "医生姓名 ",
    "app_note": "申请备注 ",
    "notice": "报告备注 ",
    "report_date": "报告发布时间 ",
    "op_user": "操作人 ",
    "report_user": "报告人 ",
    "approve_user": "批准人 ",
    "chk_result_state": "检查结果状态 ",
    "op_type": "记录本次的操作类型 ",
    "op_accept": "操作流水 ",
    "hos_count": "住院次数 ",
    "exam_type": "检查记录类别：1.门诊 2.住院",
    "bilg_dr_codg": "开单医生代码 ",
    "bilg_dr_name": "开单医生姓名 ",
    "exe_org_name": "执行机构名称",
    "appy_org_code": "申请机构代码 ",
    "exam_org_code": "检验机构代码 ",
    "exam_org_name": "检验机构名称 ",
    "exam_mtd": "检验方法 ",
    "rpot_doc": "报告医师 ",
    "exam_charge": "检查费用 ",
    "bar_code": "条形码 ",
    "pri_level": "紧急程度 ",
    "chk_specimen": "使用标准描述 ",
    "specimen_desc": "标本采集的条件说明 ",
    "test_title": "检验标题 ",
    "test_content": "诊断正文 ",
    "test_rs_state": "结果状态",
    "test_report_date": "报告时间 ",
    "test_type": "1 为门诊检验  2 为住院检验 ",
    "test_dr_name": "检验医生 ",
    "test_dr_code": "检验医生ID ",
    "audit_dr_code": "审核医生ID ",
    "audit_dr_name": "审核医生 ",
    "audit_date": "审核时间 ",
    "lab_type_code": "检查类别代码 ",
    "lab_type_name": "检查-类别名称",
    "ref_val": "参考值 ",
    "exam_unt": "检验-计量单位 ",
    "exam_rslt_val": "检验-结果(数值) ",
    "exam_rslt_dicm": "检验 - 结果(定性) ",
    "exam_item_detl_code": "检验 - 项目明细代码",
    "exam_item_detl_name": "检验 - 项目明细名称",
    "param_seq": "项目序号 ",
    "test_rpt_code": "检验报告编码",
    "test_rpt_name": "检验报告名称 ",
    "test_rs_val": "正文描述,可以是定性描述,也可以是定量数值,对于没有值的项目不使用此字段",
    "test_rs_unit": "对检验结果为数值型的项目使用此字段 ",
    "print_seq": "打印序号 ",
    "test_date": "检验日期 ",
    "normal_min": "正常值的下限值",
    "normal_max": "正常值的上限值",
    "test_true_tg": "检验的标志位 ",
    "diag_info_id": "诊断信息 ID ",
    "ipt_patn_disediag_type_code": "住院患者疾病诊断类型代码 ",
    "disediag_type": "疾病诊断类型 ",
    "diag_srt_no": "诊断排序号 ",
    "inhosp_diag_code": "院内诊断代码 ",
    "inhosp_diag_name": "院内诊断名称 ",
    "adm_dise_cond_name": "入院疾病病情名称 ",
    "adm_dise_cond_code": "入院疾病病情代码 ",
    "adm_cond": "入院病情",
    "adm_cond_code": "入院时病情代码 ",
    "high_diag_evid": "最高诊断依据 ",
    "bkup_deg": "分化程度 ",
    "bkup_deg_code": "分化程度代码 ",
    "dise_dor_no": "诊断医生编码 ",
    "dise_dor_name": "诊断医生姓名 ",
    "diag_type_name": "诊断类别名称",
    "diag_desc": "诊断描述",
    "incision_lv": "切口等级名称 0类切口,I类切口,Ⅱ类切口,Ⅲ类切口",
    "incision_lv_code": "切口等级代码 0类切口,I类切口,Ⅱ类切口,Ⅲ类切口",
    "oprn_oprt_sn": "手术操作序列号 ",
    "oprn_patn_type": "手术患者类型 ",
    "oprn_patn_type_code": "手术患者类型代码 ",
    "main_oprn_flag": "主要手术标志(1=主要手术，2=其他手术)",
    "oprn_oper_part_code": "手术操作部位代码 ",
    "oprn_con_time": "手术持续时间 分钟 ",
    "anst_copn_code": "麻醉合并症代码 参照国家卫生健康委下发的麻醉合并症代码",
    "anst_copn_name": "麻醉合并症名称 ",
    "anst_copn_dscr": "麻醉合并症描述 ",
    "canc_oprn_flag": "择取消手术标志 ",
    "nnis_asa": "NNIS分级/ASA分级 ",
    "oprn_state": "手术状态 ",
    "oprn_dept_name": "手术室名称 ",
    "oprn_dept_code": "手术室代码 ",
    "oprn_room": "手术间 ",
    "oprn_table": "手术台 ",
    "oprn_position": "手术体位 ",
    "oprn_oper_code": "手术者工号 ",
    "oprn_requirement": "手术要求 ",
    "oprn_process": "手术过程 ",
    "emr_diagnosis": "病历诊断 ",
    "micro_oper_flag": "是否为微创手术",
    "sex_code": "性别代码 ",
    "age_year": "年龄（岁） ",
    "age_month": "年龄（月） ",
    "discussion_date": "讨论日期时间 ",
    "discussion_location": "讨论地点 ",
    "discussion_list": "参加讨论人员名单 ",
    "host_name": "主持人姓名 ",
    "title_code": "专业技术职务类别代码 ",
    "inhospital_date": "入院日期时间 ",
    "pre_diagnosis_code": "术前诊断编码 ",
    "pre_diagnosis_name": "术前诊断名称 ",
    "plan_operation_code": "拟实施手术及操作编码 ",
    "plan_operation_name": "拟实施手术及操作名称 ",
    "plan_operation_part_name": "拟操作目标部位名称 ",
    "operation_date": "手术日期时间 ",
    "plan_anes_way_code": "拟实施麻醉方法代码 ",
    "operation_key": "手术要点 ",
    "op_pre_preparation": "术前准备 ",
    "operation_indication": "手术指征 ",
    "operation_plan": "手术方案 ",
    "operation_note": "注意事项 ",
    "discuss_idea": "讨论意见 ",
    "discuss_conclusion": "讨论结论 ",
    "surgeon_name": "手术者签名 ",
    "anesthetic_doctor": "麻醉医师签名 ",
    "doctor_signature": "医师签名 ",
    "signature_date": "签名日期时间 ",
    "summary_date": "小结日期 ",
    "diagnosis_basis": "诊断依据 ",
    "allergy_history_flag": "过敏史标志 ",
    "allergy_history": "过敏史 ",
    "assist_exam_result": "辅助检查结果 ",
    "operation_symp_indication": "手术适应证 ",
    "surgical_contraindication": "手术禁忌症 ",
    "consult_advice": "会诊意见 ",
    "operation_record_date": "记录日期时间 ",
    "operation_code": "手术及操作编码 ",
    "operation_name": "手术名称 ",
    "operation_part_code": "手术目标部位名称 ",
    "anesthesia_code": "麻醉方法代码 ",
    "operation_describe": "手术过程 ",
    "op_post_diag_name": "术后诊断名称 ",
    "op_post_diag_code": "术后诊断编码 ",
    "ward_inspect_date": "查房日期",
    "basic_information": "病人基本个人信息",
    "fee_list": "结算明细",
    "bing_fee_list": "病人结算明细",
    "diag_list": "结算清单+病案首页住院诊断信息",
    "mi_diag_list": "结算清单_住院诊断",
    "emr_diag_list": "电子病历_诊断信息",
    "oper_list": "结算清单_手术操作信息",
    "oper_detail_list": "电子病历_手术记录信息",
    "oper_discuss_list": "术前讨论信息",
    "oper_summary_list": "术前小结",
    "oper_first_note_list": "术后首次病程记录信息",
    "record_front_sheet": "病案首页",
    "adm_record": "病人的入院记录信息",
    "first_note": "病人的首次病程记录信息",
    "notes_list": "病人的病程记录信息",
    "resc_list": "病人的抢救记录信息",
    "order_list": "病人的医嘱信息",
    "exam_list": "病人的检查信息",
    "lab_list": "病人的检验信息",
    "lab_item_list": "病人的检验明细信息",
    "dscg_record": "病人的出院记录信息",
    "day_gap": "距离病人上一次住院间隔",
    "last_diag_list": "病人上一次诊断结果",
    "last_dscg_time": "病人上一次出院时间",
    "hospital_level": "医院等级",
    "all_diag_code": "诊断编码",
    "all_diag_name": "诊断名称",
    "all_oprn_oprt_name": "手术名称 ",
    "all_social_three_menu_name": "药品名称",
    "all_medical_three_menu_name": "药品名称",
    "all_order_name": "医嘱名称",
    "all_fee_data": "收费信息",
    "all_order_data": "医嘱信息",
    "pathology_list": "病理检查报告",
    "palg_diag": "病理诊断",
    "exam_fnd": "检查所见 ",
    "gross_apperence": "肉眼所见",
    "all_lab_item": "检验结果",
    "all_exam": "检查结果",
    "all_exam_diag": "检查结果",
    "all_lab_item_diag": "检验结果",
    "all_diag": "诊断",
    "oper_record": "手术报告",
    "sstbinfo_list": "药敏记录",
    "all_fee": "费用信息",
    "die_record": "死亡记录"
}
emr_fields = [

    "all_diag_name",
    {
        "adm_record": [

            "ifet_his",
            "ifet",
            "growth_deg",
            "algs_his",
            "hlcon",
            "mtl_stas_norm",
            "apgr",
            "nurscare_obsv_item_name",
            "nurscare_obsv_rslt",
            "adm_way",
            "bld_his",
            "oprn_his",
            "slep_info",
            "sp_info",
            "mind_info",
            "diet_info",
            "nurt",
            "mena_his",
            "main_symp",
            "spcy_info",
            "self_ablt",
            "chfcomp",
            "dise_now",
            "dise_his",
            "psn_his",
            "fmhis",
            "mrg_his",
            "asst_exam_rslt",
            "check_body",
            "prnp_trt",
            "adm_diagnosis",
            "physexm_ordn_stas",
            "physexm_tprt",
            "physexm_pule",
            "physexm_vent_frqu",
            "physexm_systolic_pre",
            "physexm_dstl_pre",
            "physexm_height",
            "physexm_wt",
            "physexm_skin_musl",
            "physexm_spef_lymph",
            "physexm_head",
            "physexm_neck",
            "physexm_chst",
            "physexm_abd",
            "physexm_finger_exam",
            "physexm_genital_area",
            "physexm_spin",
            "physexm_all_fors",
            "nersys",
            "extend_text"
        ]
    },
    {
        "first_note": [
            "checking_record",

            "prel_wm_dise_name",
            "cas_ftur",
            "chfcomp",

            "dept_name",
            "dise_evid",
            "dise_plan",
            "extend_text"
        ]
    },
    {
        "notes_list": [
            "checking_record",
            "cas_ftur",

            "extend_text"
        ]
    },

    {
        "order_list": [
            "order_name",
            "order_content",
            "drord_detl_name",
            "drug_usage_name"
        ]
    },
    "all_order_item"
    "all_lab_item",
    "all_exam",
    {
        "resc_list": [
            "resc_process",

        ]
    },
    {
        "oper_list": [
            "oprn_oprt_code",
            "oprn_oprt_name"
        ]
    },
    {
        "oper_detail_list": [
            "oprn_oprt_code",
            "oprn_oprt_name",
            "oprn_oper_part",
            "oprn_oper_part_code",
            "sinc_heal_lv",
            "sinc_heal_lv_code"
        ]
    },
    {
        "oper_discuss_list": [
            "pre_diagnosis_code",
            "pre_diagnosis_name",
            "operation_plan",
            "discuss_idea",
            "operation_note",
            "plan_operation_code",
            "plan_operation_name",
            "operation_key",
            "op_pre_preparation",
            "discuss_conclusion",
            "remark"
        ]
    },
    {
        "oper_first_note_list": [
            "operation_describe",
            "remark"
        ]
    },
    {
        "oper_summary_list": [

            "diagnosis_basis",
            "assist_exam_result",
            "operation_indication",
            "plan_operation_name",

            "plan_operation_part_name",
            "operation_note",
            "operation_key",
            "op_pre_preparation",

            "pre_diagnosis_name",
            "remark"
        ]
    },
    {
        "dscg_record": [
            "dscg_dise_dscr",
            "adm_info",
            "trt_proc_rslt_dscr",
            "dscg_info",
            "dscg_drord",
            "dscg_way_ds",
            "adm_disease_name",

            "extend_text"
        ]
    },
    {
        "pathology_list": [
            "palg_diag",
            "clinic_diag",
            "exam_fnd",
            "gross_apperence",
            "cma_matl",
            "pathy_findings"
        ]
    },
    {
        "oper_record": [

            "oprn_oprt_name",
            "bfpn_oprn_diag_name",
            "afpn_diag_name",
            "oprn_step_process",
            "oprn_findings",
            "oprn_process",
            "anst_mtd_name",

            "extend_text"
        ]
    },
    {
        "sstbinfo_list": [
            "sstbinfo_content"
        ]
    },
    {
        "fact_mi_diag_list": [
            "diag_type",
            "diag_code",
            "diag_name"
        ]
    },
    {
        "fact_oper_list": [
            "oprn_oprt_type",
            "oprn_oprt_code",
            "oprn_oprt_name"
        ]
    },
    "all_fee",

    {
        "die_record": [
            "adm_info",
            "trt_proc_dscr",

            "die_drt_rea",
            "die_dise_name",
            "extend_text"
        ]
    }
]
