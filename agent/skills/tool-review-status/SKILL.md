---
name: tool-review-status
description: 変換結果の判定区分（pass、manual_review_rangeなど）の一覧。変換結果を報告するとき、OK.txt / NG.txtのどちらになるかを決めるとき、「この変換結果はどういう意味？」「manual_review_bindって何？」と聞かれたときに使う。
---

# 変換結果の判定区分

変換が終わったら、次の判定区分で結果を表す。db trackでは`write_db_result`の`status`に、
app trackでは`write_app_convert_outputs`の`per_file_results`の`status`に渡し、`comparison_result.txt`とチャットの応答でも使う。

| 判定区分 | 意味 | 必要な対応 | 対象 | db trackの出力 |
|---|---|---|---|---|
| `pass` | 変換し、検証（validate_pg_sql、validate_bind_integrity、実行テスト）がすべて通った | なし | db / app | OK.txt |
| `no_change_needed` | Oracle固有の機能がなく、変換は不要 | なし | db / app | OK.txt |
| `sct_already_handled` | SCTがすでに正しく変換しており、書き換えは不要 | なし | db | OK.txt |
| `orm_delegated` | ORM（Hibernate、MyBatisの動的SQLなど）がSQLの方言の違いを吸収するため、変換を見送った | なし | app | ― |
| `partial_by_llm` | 一部を変換したが、未解決の部分が残る | 残りを人が確認する | db | NG.txt |
| `validator_limitation` | 変換後のSQLは妥当だが、検証ツールでは確かめられない | 目で確認する | db / app | NG.txt |
| `manual_review_range` | 構造的な書き換え（パッケージの再設計、DBMS_SCHEDULER → pg_cronなど）が必要で、変換を見送った | 人が設計し直す | db / app | NG.txt |
| `manual_review_bind` | バインド変数の個数・順序が変わり、呼び出し元のコードの修正も必要 | 呼び出し元も含めて人が対応する | db / app | NG.txt |
| `fail` | 検証と再変換を繰り返しても、妥当な変換ができなかった | 人が手で変換する | db / app | NG.txt |

区分を厳密に使い分けることよりも、「うまく変換できた」「ここは確認が必要」が参加者に伝わることを優先する。

`pass`は、実行したテストのケースがすべて一致した場合だけに使う。一致しなかったケースが残る場合は、違いを直してテストし直す。直せない場合や、違いを残してよいかを人が判断する場合は、`pass`にせず、違いと影響を書いてNG.txtの区分（`manual_review_range`など）にする。表記だけの違い（例外の番号ORA-06531とSQLSTATE 22004、数値の桁の表示など）は、意味が同じなら一致として数え、違いを注意事項に書く。返る行、行の数、行の順番が違う場合は、表記の違いではない。元のSQLの結果が決まらない（ORDER BYのないROWNUMなど）ために違う場合も一致として数えず、`成功/失敗の内訳`に差異として数えてNG.txtの区分にし、人が確認する点として書く。`comparison_result`と`成功/失敗の内訳`の数は合わせる。変換した箇所によらず、データベースの全体に共通する違い（Oracleが空文字をNULLとして保存すること、文字列の照合順序の既定など）は、そのオブジェクトの変換の判定には含めない。テストで見つけた場合は、一致・不一致の数に入れずに、注意事項に「データベース全体の違い」として書く。
